"""One local serial BF16 worker. Only the four prompt variants reach the GPU."""
from __future__ import annotations

from contextlib import redirect_stdout
from importlib.metadata import version
from math import isclose, isfinite
import platform
import sys

from .. import rua_local
from ..config import require
from ..panda import ACTIONS
from ..records import digest, encode
from .study import SURFACE, WEIGHTS, load_queue


class _SurfaceProcessor:
    """Add one fixed depth observation to the blind chat, preserving the native menu and tokenizer."""

    def __init__(self, proc, mm):
        self.proc, self.mm = proc, mm
        self.tokenizer = proc.tokenizer

    def __call__(self, *args, **kwargs):
        return self.proc(*args, **kwargs)

    def apply_chat_template(self, chat, **kwargs):
        text = self.proc.apply_chat_template(chat, **kwargs)
        anchor = "No dynamics prediction signal is available."
        require(text.count(anchor) == 1, "Blind prompt changed")
        return text.replace(anchor, anchor + SURFACE.format(mm=self.mm))


def _run(worker, item):
    evidence, proc = item["evidence"], worker.proc
    try:
        if "surface_mm" in evidence:
            worker.proc = _SurfaceProcessor(proc, evidence["surface_mm"])
        return dict(id=item["id"], **worker.run(evidence))
    finally:
        worker.proc = proc


def _number(x):
    return type(x) in (float, int) and isfinite(x) and x >= 0


def validate_pair(reply, item):
    e = item["evidence"]
    require(reply["status"] == "ok" and reply["model_sha256"] == WEIGHTS
            and reply["id"] == reply["digest"] == item["id"] == digest(e)
            and reply["mode"] == ("blind" if e["peak"] is None else "jepa")
            and reply["lead_ticks"] == 0 and reply["batch"] is False and len(reply["runs"]) == 2
            and _number(reply["ms"]) and 0 < reply["peak_mib"] <= reply["peak_reserved_mib"] <= 16384,
            "Response mismatch or missing measurement")
    for label, menu, run in zip(("normal", "reverse"), (ACTIONS, ACTIONS[::-1]), reply["runs"]):
        scores = run["scores"]
        require(set(scores) == set(menu) and all(_number(v) and v <= 1 for v in scores.values())
                and isclose(sum(scores.values()), 1, abs_tol=1e-5)
                and run["tool"] == reply[label] == max(menu, key=scores.get)
                and _number(run["mass"]) and run["mass"] <= 1.00001
                and _number(run["ms"]) and 0 < run["tokens"] <= 1536
                and len(run["prompt_sha"]) == 64 and len(bytes.fromhex(run["prompt_sha"])) == 32,
                "Malformed ballot or inconsistent winner")
    normal, reverse = reply["runs"]
    require(normal["prompt_sha"] != reverse["prompt_sha"]
            and reply["tool"] == (reply["normal"] if reply["normal"] == reply["reverse"] else "fallback"),
            "Order or consensus mismatch")


def infer(root, model):
    queue = load_queue(root)
    require(not (root / "votes.jsonl").exists(), "Prior votes exist")
    with redirect_stdout(sys.stderr):
        worker = rua_local._Worker(model, batch=False, warmup=2)
        require(worker.model_sha == WEIGHTS, "Wrong checkpoint")
        versions = {p: version(p) for p in ("torch", "transformers", "accelerate", "safetensors", "numpy", "Pillow")}
        ready = dict(**worker.ready, versions=dict(python=platform.python_version(), **versions))
        with (root / "votes.jsonl").open("x", encoding="utf-8") as out:
            print(encode(ready), file=out, flush=True)
            for i, item in enumerate(queue, 1):
                reply = _run(worker, item)
                validate_pair(reply, item)
                print(encode(reply), file=out, flush=True)
                if i % 5 == 0 or i == len(queue):
                    print(f"Fast-RUA {i}/{len(queue)}", flush=True)
    return dict(unique_inputs=len(queue), measured_forwards=2 * len(queue))
