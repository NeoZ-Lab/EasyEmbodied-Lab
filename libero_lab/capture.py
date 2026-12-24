"""Durable, lossless-in-time recording and a separate best-effort preview."""
import base64
import io
import json
import queue
import shutil
import socket
import subprocess
import threading
import time

from PIL import Image
from paths import EPISODES, SOCKET


def encode(data):
    return json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def jpeg(rgb):
    buf = io.BytesIO()
    Image.fromarray(rgb).save(buf, format="JPEG", quality=84)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


class Preview:
    """Only the newest observation can wait for JPEG compression."""
    def __init__(self):
        self.pending = queue.Queue(maxsize=1)
        self.thread = threading.Thread(target=self._loop, name="preview-jpeg", daemon=True)
        self.thread.start()

    def publish(self, message, views=None):
        try:
            self.pending.get_nowait()
        except queue.Empty:
            pass
        self.pending.put_nowait((message, views))

    def close(self):
        self.pending.put(None, timeout=3)
        self.thread.join(timeout=3)

    def _loop(self):
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
            sock.setblocking(False)
            while True:
                item = self.pending.get()
                if item is None:
                    return
                if not SOCKET.exists():
                    continue
                message, views = item
                if views is not None:
                    message = dict(message, front=jpeg(views[0]), wrist=jpeg(views[1]))
                try:
                    sock.sendto(encode(message).encode(), str(SOCKET))
                except OSError:
                    # Server restarts and slow viewers must not block the controller.
                    continue


class Recording:
    def __init__(self, info, size):
        self.info = info
        self.folder = EPISODES / ("." + info["id"] + ".partial")
        self.width = size
        self.count = 0

    def __enter__(self):
        if shutil.disk_usage(EPISODES).free < 2 * 1024**3:
            raise OSError("Less than 2 GiB free, refusing to start another recording")
        self.folder.mkdir(mode=0o700)
        cmd = [
            "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error",
            "-f", "rawvideo", "-pixel_format", "rgb24", "-video_size",
            f"{2*self.width}x{self.width}", "-framerate", str(self.info["video_fps"]),
            "-i", "pipe:0", "-an", "-filter_threads", "1", "-c:v", "libx264",
            "-threads", "1", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", str(self.folder / "video.mp4"),
        ]
        self.trace = (self.folder / "trace.jsonl").open("w", encoding="utf-8")
        try:
            self.ffmpeg = subprocess.Popen(cmd, stdin=subprocess.PIPE, start_new_session=True)
        except BaseException:
            self.trace.close()
            raise
        return self

    def write(self, row, views):
        if row["step"] != self.count:
            raise ValueError("Recording requires contiguous observations, starting at step 0")
        frame = Image.new("RGB", (2 * self.width, self.width))
        for x, pixels in enumerate(views):
            if pixels.shape != (self.width, self.width, 3) or pixels.dtype != "uint8":
                raise ValueError("Expected two square RGB uint8 observations")
            frame.paste(Image.fromarray(pixels), (x * self.width, 0))
        if self.count == 0:
            frame.save(self.folder / "poster.jpg", quality=89)
        self.ffmpeg.stdin.write(frame.tobytes())
        self.trace.write(encode(row) + "\n")
        self.last = row
        self.count += 1

    def __exit__(self, kind, exc, traceback):
        try:
            self.trace.close()
            self.ffmpeg.stdin.close()
        finally:
            try:
                code = self.ffmpeg.wait(timeout=25)
            except subprocess.TimeoutExpired:
                self.ffmpeg.kill()
                self.ffmpeg.wait()
                raise
        if kind is not None:
            return
        if code != 0 or not self.count or not self.last["done"]:
            raise RuntimeError(f"Incomplete episode or ffmpeg error {code}")
        meta = dict(self.info, steps=self.last["step"], success=self.last["success"],
                    duration=self.count / self.info["video_fps"], frames=self.count,
                    finished_at=time.time())
        (self.folder / "meta.json").write_text(encode(meta) + "\n", encoding="utf-8")
        # Only publish a complete group of files. The preview never reads partial recordings.
        self.folder.rename(EPISODES / self.info["id"])
