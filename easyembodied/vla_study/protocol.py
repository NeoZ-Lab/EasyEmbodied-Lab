"""Fixed study design shared by the CUDA runner and the offline auditor. Author ZZH."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path

HORIZONS = {"libero_spatial": 280, "libero_object": 280, "libero_goal": 300, "libero_10": 520}
STRIDES = (10, 5, 25)
HERE = Path(__file__).resolve().parent
PINS = json.loads((HERE.parent / "libero_pins.json").read_text(encoding="utf-8"))


def check(condition, message):
    if not condition:
        raise ValueError(message)


def digest(obj):
    data = json.dumps(obj, allow_nan=False, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return sha256(data.encode()).hexdigest()


def file_hash(path):
    h = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def write(path, obj):
    data = json.dumps(obj, allow_nan=False, sort_keys=True, indent=2, ensure_ascii=False)
    with path.open("x", encoding="utf-8") as stream:
        stream.write(data + "\n")


def trial(suite, reset, stride, role="main"):
    suite_id = tuple(HORIZONS).index(suite)
    case = f"{suite}-0-r{reset}"
    return dict(case=case, id=f"{role}-{case}-k{stride}", role=role, suite=suite, task_id=0,
                horizon=HORIZONS[suite], reset=reset, env_seed=42 + reset, stride=stride,
                noise_base=42 + 100000 * suite_id + 1000 * reset,
                limit=12 if role == "warmup" else HORIZONS[suite])


def plan(smoke=False):
    # Rotate the three conditions. Each occupies every position once per task.
    runs = [trial("libero_spatial", 3, 10, "warmup")]
    if not smoke:
        for i, suite in enumerate(HORIZONS):
            for reset in range(3):
                start = (i + reset) % len(STRIDES)
                for stride in STRIDES[start:] + STRIDES[:start]:
                    runs.append(trial(suite, reset, stride))
        runs.append(trial("libero_spatial", 0, 10, "repeat"))
    return dict(
        schema=1, experiment="SmolVLA / LIBERO · execution length", smoke=smoke,
        prediction="Shorter execution increases inference cost per control. Success may change either way.",
        primary="Native success within each task horizon, paired against k=10",
        secondary=["synchronized select_action time per control", "model calls", "command divergence",
                   "commands outside [-1,1]", "steps to success when both succeed"],
        sampling="CUDA float32 Gaussian generator seeded with noise_base + zero-based control tick",
        control_hz=20, chunk_size=50, denoising_steps=10, reference=10, settle=10,
        control_mode="relative", pins_sha256=digest(PINS), runs=runs)
