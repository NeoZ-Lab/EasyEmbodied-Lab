"""Keep both policy releases on one specified card in sequence. Rendering stays on the CPU."""
from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path

from paths import CODE, DATA

ROOT = DATA.parent
MODELS = ("pi05", "pi05-jepa")
TASKS = (4, 5)
SEEDS = (42, 43, 44)
CONDITIONS = ("none", "occlude")
NOISE = 2441
START, LENGTH = 20, 20
SOURCES = ("libero_lab/worker.py", "libero_lab/experiment.py", "libero_lab/policy.py",
           "libero_lab/sim.py", "libero_lab/control.py", "libero_lab/snapshot.py", "libero_lab/capture.py",
           "inference/client.py", "inference/pi05.py", "inference/service.py",
           "inference/weights.json", "easyembodied/pi_study/run.py", "tools/pi_study.sh")


def check(ok, message):
    if not ok:
        raise ValueError(message)


def write(path, obj):
    with path.open("x", encoding="utf-8") as out:
        json.dump(obj, out, sort_keys=True, allow_nan=False, ensure_ascii=False)
        out.write("\n")


def file_sha(path):
    return sha256(path.read_bytes()).hexdigest()


def design():
    info = json.loads((CODE / "inference/weights.json").read_text())
    deps = DATA / "deps"
    return dict(schema=1, author="ZZH", tasks=list(TASKS), seeds=list(SEEDS), conditions=list(CONDITIONS),
                start=START, length=LENGTH, model_order=list(MODELS), noise=NOISE, hz=20, horizon=220,
                stride=5, plan_length=10, input_size=256, preview=False, renderer="cpu", monitor="off",
                outcome="native task success within 220 steps, matched by task, seed and condition",
                policy_paths={k: info[k]["prefix"] for k in MODELS},
                normalization={k: file_sha(DATA / "models" / k / "assets/physical-intelligence/libero/norm_stats.json")
                               for k in MODELS},
                libero=(deps / "LIBERO/.revision").read_text().strip(),
                openpi=(deps / "openpi-jepawam/.release").read_text().strip(),
                sampler=file_sha(deps / "openpi-jepawam/src/openpi/models/pi0.py"),
                starts={str(k): file_sha(DATA / "datasets" / f"libero_spatial_t{k}.npy") for k in TASKS},
                sources={k: file_sha(CODE / k) for k in SOURCES})


def jobs(policy, index):
    from libero_lab.worker import expand_jobs, parse_args

    jobs = []
    for task in TASKS:
        args = parse_args(["--policy", policy, "--task", str(task), "--gpu", str(index),
                           "--seed", str(SEEDS[0]), "--episodes", str(len(SEEDS)), "--noise", str(NOISE),
                           "--conditions", ",".join(CONDITIONS), "--fault-at", str(START),
                           "--fault-steps", str(LENGTH), "--monitor", "off", "--calibration", "none",
                           "--tag", "matched-" + policy])
        jobs.extend(expand_jobs(args))
    check([(j.task, j.seed, j.fault) for j in jobs] ==
          [(t, s, c) for t in TASKS for s in SEEDS for c in CONDITIONS], "Changed native job order")
    return jobs


class Witness:
    """Record the exact RGB streams and state at reset and the first affected policy input."""

    def publish(self, row, views=None):
        if not views or row["step"] not in (0, START):
            return
        import numpy as np
        from OpenGL import GL

        renderer = GL.glGetString(GL.GL_RENDERER).decode()
        check("llvmpipe" in renderer.lower() or "softpipe" in renderer.lower(), "Expected Mesa software EGL")
        path = ROOT / "witness" / f'{row["episode"]}-{row["step"]}.npz'
        with path.open("xb") as out:
            np.savez_compressed(out, front=views[0], wrist=views[1], state=row["state"], renderer=renderer,
                                key=row["key"], signature=row["signature"])


def main():
    from inference.client import PROFILE, allocate, inventory, verify
    from paths import prepare
    from libero_lab.worker import experiments

    check(DATA.name == "raw" and os.environ["EMBODIED_RENDERER"] == "cpu"
          and PROFILE == "a800-batch1" and not os.environ.get("CUDA_VISIBLE_DEVICES"),
          "Use the dedicated tools/pi_study.sh launcher")
    prepare()
    (ROOT / "witness").mkdir()
    uuid = os.environ["PI_STUDY_GPU"]
    for policy in MODELS:
        verify(policy)
    write(ROOT / "design.json", design())
    for policy in MODELS:
        matches = [card for card in inventory() if card["uuid"] == uuid]
        check(len(matches) == 1, "Expected one matching GPU")
        index = matches[0]["index"]
        plan = allocate([policy], str(index), cards=matches)[policy]
        check(plan["uuid"] == uuid and plan["limit"] == 8192, "Unexpected memory allocation")
        print("RUN", policy, "GPU", index, "free MiB", plan["free"], "limit", plan["limit"], flush=True)
        results = experiments(jobs(policy, index), Witness(), lambda: False)
        write(ROOT / (policy + ".json"), results)


if __name__ == "__main__":
    main()
