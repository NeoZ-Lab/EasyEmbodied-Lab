"""Lightweight interface for an existing local teaching server. Author ZZH."""
from __future__ import annotations

from base64 import b64encode
import json
import os
from pathlib import Path
import select
import subprocess
import sys
from threading import Lock
from time import monotonic, perf_counter

from .data import HERE, PANEL, observations, validate


def environment(base):
    """Never pass the host process's network, token or Python configuration to the worker."""
    for name in ("home", "tmp", "cache", "config"):
        (base / name).mkdir(parents=True, exist_ok=True, mode=0o700)
    cache = base / "cache"
    return dict(PATH=os.defpath, LANG="C.UTF-8", HOME=str(base / "home"), TMPDIR=str(base / "tmp"),
                XDG_CACHE_HOME=str(cache), XDG_CONFIG_HOME=str(base / "config"),
                HF_HOME=str(cache / "huggingface"), TORCH_HOME=str(cache / "torch"),
                NUMBA_CACHE_DIR=str(cache / "numba"), MPLCONFIGDIR=str(cache / "mpl"),
                TORCHINDUCTOR_CACHE_DIR=str(cache / "inductor"), TRITON_CACHE_DIR=str(cache / "triton"),
                CUDA_VISIBLE_DEVICES="", NVIDIA_VISIBLE_DEVICES="none", TORCH_COMPILE_DISABLE="1",
                HF_HUB_OFFLINE="1", HF_DATASETS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
                HF_HUB_DISABLE_IMPLICIT_TOKEN="1", TRANSFORMERS_OFFLINE="1", WANDB_MODE="disabled",
                OMP_NUM_THREADS="2", MKL_NUM_THREADS="2", OPENBLAS_NUM_THREADS="1", NUMEXPR_NUM_THREADS="1",
                POLARS_MAX_THREADS="1", TOKENIZERS_PARALLELISM="false", RAYON_NUM_THREADS="1")


def _reply(stream):
    deadline = monotonic() + 165
    pending = bytearray()
    while len(pending) < 131072:
        wait = deadline - monotonic()
        if wait <= 0 or not select.select([stream], [], [], wait)[0]:
            raise RuntimeError("Local CPU inference timed out")
        part = os.read(stream.fileno(), 65536)
        if not part:
            raise RuntimeError("CPU inference unavailable. Check the local CPU environment and pinned files")
        pending.extend(part)
        if pending.endswith(b"\n"):
            result = json.loads(pending)
            if result.get("scope") != "live_cpu_open_loop":
                break
            return result
    raise RuntimeError("Unexpected local worker response")


class Session:
    """One reusable worker per server. Model loading only begins after a valid request."""

    def __init__(self, root, python=None):
        self.root = Path(root).absolute()
        self.python = os.fspath(python or os.environ.get("EASYEMBODIED_VLA_PYTHON") or sys.executable)
        self._lock = Lock()
        self._page_lock = Lock()
        self._html = None
        self._worker = None

    def page(self):
        with self._page_lock:
            if self._html is None:
                frames = []
                for row in observations(self.root):
                    image = [b64encode(x).decode("ascii") for x in row.pop("pngs")]
                    frames.append(dict(**row, images=image))
                data = json.dumps(dict(frames=frames, panel=PANEL), allow_nan=False, separators=(",", ":"))
                template = (HERE / "page.html").read_text(encoding="utf-8")
                html = template.replace("__CSS__", (HERE / "page.css").read_text(encoding="utf-8"))
                html = html.replace("__JS__", (HERE / "page.js").read_text(encoding="utf-8"))
                self._html = html.replace("__DATA__", data.replace("<", r"\u003c")).encode("utf-8")
            return self._html

    def _start(self):
        base = self.root.parent / "vla-live"
        env = environment(base)
        self._worker = subprocess.Popen([self.python, "-I", "-B", "-u", str(HERE / "worker.py"), str(self.root)],
                                        cwd=base, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, bufsize=0)

    def _stop(self):
        worker, self._worker = self._worker, None
        if worker is None:
            return
        worker.stdin.close()
        try:
            worker.wait(timeout=3)
        except subprocess.TimeoutExpired:
            worker.kill()
            worker.wait()
        finally:
            worker.stdout.close()

    def close(self):
        with self._lock:
            self._stop()

    def run(self, params):
        request = validate(params)
        if not self._lock.acquire(blocking=False):
            raise RuntimeError("The local SmolVLA worker is busy")
        try:
            start = perf_counter()
            if self._worker is None or self._worker.poll() is not None:
                self._stop()
                self._start()
            self._worker.stdin.write(json.dumps(request, ensure_ascii=False).encode() + b"\n")
            result = _reply(self._worker.stdout)
            result["elapsed_ms"] = (perf_counter() - start) * 1000
            return result
        except RuntimeError:
            self._stop()
            raise
        except (ValueError, OSError) as error:
            self._stop()
            raise RuntimeError("Local CPU worker is unavailable") from error
        finally:
            self._lock.release()
