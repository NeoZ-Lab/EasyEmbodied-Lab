"""Strict, local Fast-RUA request/receipt matching. Only the child imports Torch."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
from math import isclose, isfinite
import os
from pathlib import Path
import select
import subprocess
from time import perf_counter_ns

from ..config import require
from ..panda import ACTIONS
from ..records import encode
from ..rua_local import digest


def ballot(req, response, sha):
    """Strict agreement. Ties in either order abstain, even if the worker broke a tie."""
    try:
        if (response["id"] != req["id"] or response["status"] != "ok" or response["batch"] is not False
                or response["digest"] != digest(req["evidence"]) or response["model_sha256"] != sha
                or response["mode"] != "jepa" or response["lead_ticks"] != req["evidence"]["lead_ticks"]):
            return "invalid"
        votes = response["runs"]
        if len(votes) != 2:
            return "invalid"
        tie = False
        for name, vote, order in zip(("normal", "reverse"), votes, (ACTIONS, ACTIONS[::-1])):
            scores = vote["scores"]
            if (set(scores) != set(order)
                    or any(type(s) not in (int, float) or not isfinite(s) or not 0 <= s <= 1
                           for s in scores.values())
                    or not isclose(sum(scores.values()), 1., abs_tol=1e-5)
                    or vote["tool"] != response[name] or vote["tool"] != max(order, key=scores.get)):
                return "invalid"
            tie |= scores["inspect"] == scores["reuse"]
        agree = response["normal"] == response["reverse"]
        if response["tool"] != (response["normal"] if agree else "fallback"):
            return "invalid"
        return "tie" if tie else response["tool"] if agree else "conflict"
    except (KeyError, TypeError, IndexError, ValueError):
        return "invalid"


def _line(proc, seconds):
    require(select.select([proc.stdout], [], [], seconds)[0], "RUA child timeout")
    line = proc.stdout.readline(65537)
    require(line.endswith(b"\n") and len(line) <= 65536, "Incomplete RUA reply")
    return json.loads(line)


def _infer(proc, req, sha, start):
    data = (encode(req) + "\n").encode()
    require(len(data) <= 16384, "RUA request too large")
    proc.stdin.write(data)
    proc.stdin.flush()
    sent = perf_counter_ns()
    reply = _line(proc, 120)
    verdict = ballot(req, reply, sha)
    received = perf_counter_ns()
    return dict(response=reply, verdict=verdict, sent_ms=(sent-start) / 1e6,
                received_ms=(received-start) / 1e6)


@contextmanager
def worker(python, model):
    device = os.environ.get("CUDA_VISIBLE_DEVICES", "")
    require(device and "," not in device, "Choose one available GPU for the local RUA child")
    # No credentials or proxy variables are needed for a local model directory.
    keys = ("PATH", "HOME", "LD_LIBRARY_PATH", "TMPDIR", "XDG_CACHE_HOME", "XDG_CONFIG_HOME",
            "HF_HOME", "TORCH_HOME", "CUDA_VISIBLE_DEVICES", "CUDA_CACHE_PATH", "PYTHONPYCACHEPREFIX",
            "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "EMBODIED_DATA", "LC_ALL")
    env = {k: os.environ[k] for k in keys if k in os.environ}
    env.update(PYTHONNOUSERSITE="1", HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
               HF_HUB_DISABLE_IMPLICIT_TOKEN="1")
    root = Path(__file__).resolve().parents[2]
    cmd = [str(python.absolute()), "-Bu", "-m", "easyembodied.rua_local", "--model",
           str(model.resolve(strict=True)), "--warmup", "2"]
    start = perf_counter_ns()
    proc = subprocess.Popen(cmd, env=env, cwd=root, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    pool = ThreadPoolExecutor(max_workers=1)
    try:
        ready = _line(proc, 300)
        require(ready.get("status") == "ready" and ready["batch"] is False,
                "Local serial RUA unavailable. Check the environment, model and free device memory.")
        ready["startup_ms"] = (perf_counter_ns() - start) / 1e6

        def submit(req, start_ns):
            return pool.submit(_infer, proc, req, ready["model_sha256"], start_ns)

        yield ready, submit
    finally:
        try:
            proc.stdin.close()
            proc.wait(timeout=10)
        except (subprocess.TimeoutExpired, BrokenPipeError):
            proc.kill()
            proc.wait()
        pool.shutdown(wait=True, cancel_futures=True)
        proc.stdout.close()
