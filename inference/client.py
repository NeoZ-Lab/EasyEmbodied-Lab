"""Simulator-side GPU selection and lifetime management."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import socket
import subprocess
import time

from inference.wire import receive, send
from paths import CODE, DATA


PROFILE = os.getenv("EMBODIED_MEMORY_PROFILE", "default")
HEADROOM = 4096
PYTHON = DATA / "inference-venv/bin/python"


def memory_limits(profile):
    """Framework limits and estimated extra CUDA memory, both in MiB."""
    if profile == "default":
        limits = {"pi05": 12288, "pi05-jepa": 12288, "teacher": 4608, "rua": 13312}
        return limits, {k: 1280 for k in limits}
    if profile in ("a800-batch1", "a800-stream"):
        # Only profiled on the pinned LIBERO releases at batch size one.
        stream = profile == "a800-stream"
        return ({"pi05": 8192, "pi05-jepa": 8192, "teacher": 2432, "rua": 2432 if stream else 10752},
                {"pi05": 1280, "pi05-jepa": 1280, "teacher": 768, "rua": 768 if stream else 640})
    raise ValueError(f"Unknown EMBODIED_MEMORY_PROFILE {profile!r}")


LIMITS, OVERHEAD = memory_limits(PROFILE)


def inventory():
    fields = "index,uuid,memory.total,memory.free,utilization.gpu"
    rows = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=" + fields, "--format=csv,noheader,nounits"],
        text=True, timeout=12)
    cards = []
    for row in rows.strip().splitlines():
        idx, uuid, total, free, busy = [v.strip() for v in row.split(",")]
        cards.append(dict(index=int(idx), uuid=uuid, total=int(total), free=int(free),
                          busy=int(busy) if busy.isdigit() else 100))
    return cards


def allocate(names, gpu="auto", cards=None, *, profile=PROFILE):
    if not names:
        return {}
    cards = [c.copy() for c in (inventory() if cards is None else cards)]
    if gpu != "auto":
        allowed = {int(i) for i in gpu.split(",")}
        cards = [c for c in cards if c["index"] in allowed]
    limits, overhead = memory_limits(profile)
    sizes = {n: limits[n] + overhead[n] for n in names}
    order = sorted(sizes, key=sizes.get, reverse=True)

    def place(i):
        if i == len(order):
            return {}
        name = order[i]
        # Prefer the original load-aware choice. Backtrack if that would
        # prevent the remaining processes from fitting on shared cards.
        for card in sorted(cards, key=lambda c: c["free"] - c["busy"]*80, reverse=True):
            if card["free"] < sizes[name] + HEADROOM:
                continue
            card["free"] -= sizes[name]
            rest = place(i+1)
            card["free"] += sizes[name]
            if rest is not None:
                return {name: dict(card, limit=limits[name]), **rest}
        return None

    plan = place(0)
    if plan is None:
        raise RuntimeError(f"No GPU assignment for {sizes} MiB with {HEADROOM} MiB spare per card")
    return plan


def env_for(card):
    upstream = DATA/"deps/openpi-jepawam"
    env = os.environ.copy()
    cuda = Path(env.get("CUDA_HOME") or "/usr/local/cuda")
    if (cuda/"bin/ptxas").is_file():
        env["PATH"] = str(cuda/"bin") + os.pathsep + env["PATH"]
        env["CUDA_HOME"] = str(cuda)
    for k in ("MUJOCO_EGL_DEVICE_ID", "LIBGL_ALWAYS_SOFTWARE", "PYOPENGL_PLATFORM",
              "__EGL_VENDOR_LIBRARY_FILENAMES", "XLA_PYTHON_CLIENT_ALLOCATOR",
              "XLA_PYTHON_CLIENT_MEM_FRACTION", "XLA_CLIENT_MEM_FRACTION", "PYTHONHOME"):
        env.pop(k, None)
    env.update(
        EMBODIED_DATA=str(DATA), CUDA_VISIBLE_DEVICES=card["uuid"], PYTHONDONTWRITEBYTECODE="1",
        PYTHONPATH=os.pathsep.join(map(str, [CODE, upstream/"src", upstream/"packages/openpi-client/src"])),
        OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="2", OMP_NUM_THREADS="2",
        CUDA_CACHE_PATH=str(DATA/"cache/cuda"), XDG_CONFIG_HOME=str(DATA/"config"),
        TMPDIR=str(DATA/"tmp"), HF_HOME=str(DATA/"cache/hf"), TORCH_HOME=str(DATA/"cache/torch"),
        OPENPI_DATA_HOME=str(DATA/"cache/openpi"), PYTHONNOUSERSITE="1",
        XDG_CACHE_HOME=str(DATA/"cache"), TRITON_CACHE_DIR=str(DATA/"cache/triton"),
        TORCHINDUCTOR_CACHE_DIR=str(DATA/"cache/torchinductor"),
        JAX_COMPILATION_CACHE_DIR=str(DATA/"cache/jax"), JAX_PLATFORMS="cuda",
        # A bounded contiguous pool avoids fragmenting the large Orbax
        # embedding during parallel checkpoint restoration.
        XLA_PYTHON_CLIENT_PREALLOCATE="false" if PROFILE == "default" else "true",
        XLA_PYTHON_CLIENT_MEM_FRACTION=str(card["limit"]/card["total"]),
        TOKENIZERS_PARALLELISM="false", TRANSFORMERS_OFFLINE="1", HF_HUB_OFFLINE="1",
    )
    return env


def verify(name):
    if not PYTHON.is_file():
        raise FileNotFoundError("Missing inference environment. Run ./lab models")
    if name == "teacher":
        path = DATA/"models/vjepa2_1_vitg_384.safetensors"
        if not path.is_file() or path.stat().st_size != 4053119624:
            raise FileNotFoundError(f"Run ./lab models to install {path}")
        return
    info = json.loads((CODE/"inference/weights.json").read_text())[name]
    root = DATA/"models"/name
    record = root/".verified"
    if not record.exists() or json.loads(record.read_text()) != {k: info[k] for k in ("repo", "revision")}:
        raise RuntimeError(f"Missing or unverified release of {name}. Run ./lab models")
    for rel, (size, _) in info["files"].items():
        if (root/rel).stat().st_size != size:
            raise RuntimeError(f"Incomplete artifact {name}/{rel}")


class Client:
    def __init__(self, name, card):
        self.name, self.card, self.info = name, card, {}
        self.calls, self.infer_ms, self.peak_mib = 0, 0., 0
        self.sock, child = socket.socketpair()
        with child:
            self.proc = subprocess.Popen(
                [str(PYTHON), "-B", "-u", "-m", "inference.service", str(child.fileno()),
                 name, str(card["limit"])], env=env_for(card), cwd=CODE, pass_fds=(child.fileno(),),
                start_new_session=True, stdin=subprocess.DEVNULL)

    def ready(self):
        self.sock.settimeout(360)
        meta, _ = receive(self.sock)
        if meta.get("status") != "ready":
            raise RuntimeError(f"{self.name} load failed: {meta}")
        self.info = dict(meta, gpu=self.card["index"], limit_mib=self.card["limit"], memory_profile=PROFILE)
        if self.name == "teacher":
            self.info["revision"] = (DATA/"deps/vjepa2/.release").read_text().strip()
        else:
            self.info.update(json.loads((DATA/"models"/self.name/".verified").read_text()))
        if self.name.startswith("pi05"):
            self.info["openpi_revision"] = (DATA/"deps/openpi-jepawam/.release").read_text().strip()
        print("MODEL", json.dumps(self.info), flush=True)

    def request(self, arrays, timeout=60, **fields):
        self.calls += 1
        if self.sock.fileno() < 0:
            raise RuntimeError(f"{self.name} process unavailable")
        before = time.monotonic()
        try:
            send(self.sock, fields, arrays, deadline=before+timeout)
            meta, values = receive(self.sock, deadline=before+timeout)
            if time.monotonic()-before > timeout:
                raise TimeoutError("Late model response")
        except (TimeoutError, EOFError, OSError):
            # A late answer must never be consumed by a subsequent observation.
            self.abort()
            raise
        if meta.get("status") != "ok":
            self.abort()
            raise RuntimeError(f"{self.name} inference failed: {meta.get('error')}")
        meta["total_ms"] = round(1000*(time.monotonic()-before), 2)
        self.infer_ms += meta["infer_ms"]
        self.peak_mib = max(self.peak_mib, meta.get("peak_mib", 0))
        return meta, values

    def abort(self):
        # Never wait for CUDA context teardown on the control path. The dead
        # socket invalidates any delayed result immediately.
        self.sock.close()
        if self.proc.poll() is None:
            self.proc.terminate()

    def reap(self):
        if self.proc.poll() is None:
            try:
                self.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()

    def close(self):
        if getattr(self,"closed",False):
            return
        print("RELEASE", self.name, self.calls, "calls", round(self.infer_ms), "ms",
              self.peak_mib, "MiB peak", flush=True)
        if self.sock.fileno() != -1:
            try:
                self.sock.settimeout(1)
                send(self.sock, {"close": True})
                self.sock.close()
                self.proc.wait(timeout=12)
            except (OSError, subprocess.TimeoutExpired):
                self.abort()
        self.reap()
        self.closed = True


class Models(dict):
    def __init__(self, names, gpu="auto", notice=None):
        super().__init__()
        self.stack = ExitStack()
        self.names = list(dict.fromkeys(names))
        self.gpu = gpu
        self.notice = notice

    def release_recovery(self):
        if "rua" in self:
            self.pop("rua").close()
            print("RUA released after budget exhaustion",flush=True)

    def ensure_recovery(self):
        """A timed-out reply invalidates the socket. Restart only between episodes."""
        if "rua" not in self or self["rua"].sock.fileno() >= 0:
            return
        self["rua"].reap()
        card = allocate(["rua"], self.gpu)["rua"]
        if self.notice:
            self.notice(f"正在 GPU {card['index']} 上重新加载 Fast-RUA")
        fresh = Client("rua", card)
        self.stack.callback(fresh.close)
        fresh.ready()
        self["rua"] = fresh

    def __enter__(self):
        for name in self.names:
            verify(name)
        plan = allocate(self.names, self.gpu)
        try:
            if self.notice and plan:
                self.notice("正在加载模型  " + " · ".join(
                    f"{name} (GPU {card['index']})" for name,card in plan.items()))
            for name in self.names:
                self[name] = Client(name, plan[name])
                self.stack.callback(self[name].close)
            for child in self.values():
                child.ready()
                if self.notice:
                    self.notice(f"GPU {child.card['index']} 上的 {child.name} 已加载，正在准备仿真")
            return self
        except BaseException:
            self.stack.close()
            raise

    def __exit__(self, *args):
        self.stack.close()
