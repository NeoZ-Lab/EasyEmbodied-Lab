"""Verify a saved SmolVLA/LIBERO trace offline. This never runs a model. Author ZZH."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from math import isclose, isfinite, sqrt
import os
from pathlib import Path
from statistics import NormalDist, mean
import re
import sys
from urllib.parse import unquote, urlparse

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from easyembodied.config import read_config, require, resolve
from easyembodied.records import compare, digest, paired_digest
from easyembodied.resources import PINS

# TASK_SUITE_MAX_STEPS in LeRobot 0.7.1. Never infer a native horizon from a trace length.
HORIZONS = dict(libero_spatial=280, libero_object=280, libero_goal=300, libero_10=520)
DATA = PINS["dataset"]


def load_stats(path=None):
    if path is None:
        root = os.environ.get("EMBODIED_DATA")
        if not root:
            return None
        repo = "datasets--" + DATA["repo_id"].replace("/", "--")
        path = (Path(root) / "lab-platform/cache/huggingface/hub" / repo / "snapshots" /
                DATA["revision"] / "meta/stats.json")
        if not path.exists():
            return None
    raw = path.read_bytes()
    require(sha256(raw).hexdigest() == DATA["files"]["meta/stats.json"], "Incorrect stats.json SHA-256")
    return json.loads(raw)


def vector(x, size):
    return isinstance(x, list) and len(x) == size and all(type(v) in (int, float) and isfinite(v) for v in x)


def check_frame(f, where, stats, errors, *, target="action"):
    # The 144px JPEG previews cannot reproduce the recorded full-resolution RGB hashes.
    require(vector(f["state"], 8) and len(f["image_sha256"]) == len(f["images"]) == 2
            and all(re.fullmatch("[0-9a-f]{64}", h) for h in f["image_sha256"])
            and all(x.startswith("data:image/jpeg;base64,") for x in f["images"]), f"{where} sensors")
    if target is None:
        require(set(f) == {"tick", "state", "images", "image_sha256"}, f"{where} terminal action")
        return
    require(vector(f["normalized_state"], 8) and vector(f["model_action"], 7)
            and vector(f[target], 7) and isfinite(f["latency_ms"])
            and f["latency_ms"] >= 0, f"{where} model inputs or outputs")
    if stats is not None:
        for k, normalized, raw in (("observation.state", "normalized_state", "state"),
                                   ("action", "model_action", target)):
            pairs = zip(f[normalized], stats[k]["std"], stats[k]["mean"], f[raw], strict=True)
            error = max(abs(z * std + mean - value) for z, std, mean, value in pairs)
            require(error < 1e-6, f"{where} {k} inverse transform error {error}")
            errors[k] = max(errors.get(k, 0), error)


def check_manifest(m, cfg):
    # Verify the recorded identity. This does not authenticate a run or require
    # the current checkout to contain exactly the same source files.
    names = {"__main__.py", "config.py", "records.py", "libero.py",
             *(name + ".py" for name in cfg.task.modules)}
    require(type(m["schema"]) is int and m["schema"] == 1 and set(m["sources"]) == names
            and all(re.fullmatch("[0-9a-f]{64}", s) for s in m["sources"].values())
            and m["runner_sha256"] == digest(m["sources"]), "Wrong schema or runner fingerprint")
    lock = Path(__file__).resolve().parents[1] / "easyembodied/requirements-libero-cpu.txt"
    expected = {}
    for line in lock.read_text(encoding="utf-8").splitlines():
        if " @ " in line:
            name, url = line.split(" @ ", 1)
            expected[name] = unquote(Path(urlparse(url).path).name).split("-")[1]
        elif "==" in line:
            name, version = line.split("==", 1)
            expected[name.split("[")[0]] = version
    for name in ("lerobot", "hf-libero", "torch", "torchvision", "mujoco", "numpy",
                 "robosuite", "gymnasium", "transformers", "datasets"):
        require(m["versions"].get(name) == expected[name], f"Version differs from CPU lock for {name}")


def check_interval(bounds, successes, n):
    """Cross-check the native LeRobot 95% Wilson interval in percent."""
    z = NormalDist().inv_cdf(0.975)
    p = successes / n
    center = successes + z * z / 2
    radius = z * sqrt(n * p * (1 - p) + z * z / 4)
    expected = [100 * (center + sign * radius) / (n + z * z) for sign in (-1, 1)]
    require(vector(bounds, 2) and all(isclose(x, y, abs_tol=1e-9) for x, y in zip(bounds, expected)),
            "Wrong success interval")


def audit(run, stats=None, allow_short=False):
    m, e, trials = run["manifest"], run["evidence"], run["trials"]
    require(m["config"]["task"] == "libero", "Expected the LIBERO example")
    cfg = resolve(m["config"])
    check_manifest(m, cfg)
    require(paired_digest(trials) == m["paired_sha256"], "Paired decision fingerprint mismatch")
    opt = cfg.parameters
    horizon = HORIZONS[opt.suite]
    cap = min(opt.max_steps or horizon, horizon)
    scope = "short_test" if cap < horizon else "native"
    require(e["native_horizon"] == horizon and e.get("scope") == scope, "Wrong horizon or scope")
    require(allow_short or scope == "native", "Capped run requires --allow-short")
    pins = {k: {p: v for p, v in pin.items() if p != "files"} for k, pin in PINS.items()}
    require(e["pinned_sha256"] == digest(PINS) and e["upstream"] == pins, "Different upstream revisions")
    require(m["backend"] == cfg.task.backend and m["port"] == cfg.task.port
            and m["methods"] == ["smolvla"] and m["hz"] == e["hz"] == cfg.task.hz
            and e["origin"] == "libero" and e["models"] == {"SmolVLA": "live"}
            and e["control_mode"] == "relative" and e.get("reset") == "fixed"
            and e.get("renderer") in ("egl", "osmesa")
            and e["parameters"] == 450046176 and e["rename_map"] == {
                "observation.images.image": "observation.images.camera1",
                "observation.images.image2": "observation.images.camera2"}
            and (e["chunk_size"], e["n_action_steps"], e["denoising_steps"]) == (50, 10, 10),
            "Unexpected policy or control settings")
    sample = e["dataset"]
    require(sample["repo_id"] == DATA["repo_id"] and sample["episode"] == 0 and sample["fps"] == 10
            and sample["frame"] == opt.dataset_frame and sample["total_episodes"] == 1693
            and sample["frames"] == 214 and sample["task"]
            and sample["source"] == "inference" and vector(sample["action"], 7), "Dataset example mismatch")
    errors = {}
    # The prediction is the postprocessed model output. The dataset action is only a reference.
    check_frame(sample, "dataset", stats, errors, target="prediction")
    group = f"{opt.suite}-{opt.task_id}"
    require(len(trials) == opt.episodes, "Missing native episodes")
    instruction = trials[0]["observation"]["task"]
    require(isinstance(instruction, str) and instruction.strip(), "Missing language instruction")
    successes = steps = calls = outside = 0
    by_axis = [0] * 7
    for i, row in enumerate(trials):
        key = f"{group}-{i}"
        require(row["id"] == key and row["group"] == group and row["tick"] == 0
                and row["seed"] == cfg.seed + i and type(row.get("reset_index")) is int
                and row["reset_index"] == i, f"{key} reset order")
        require(row["decisions"]["smolvla"] == dict(action="smolvla", source="smolvla", reason="rollout")
                and set(row["streams"]) == set(row["outcomes"]) == {"smolvla"}, f"{key} policy")
        frames, out = row["streams"]["smolvla"], row["outcomes"]["smolvla"]
        n, ok = len(frames) - 1, out["ok"]
        require(type(ok) is bool and 0 < n <= cap and n == out["end"] and out["seconds"] == n / 20,
                f"{key} episode length")
        require(row["start"] == digest(frames[0]["state"] + frames[0]["image_sha256"])
                and row["observation"]["task"] == instruction and all(row["observation"][k] == frames[0][k]
                for k in ("state", "images", "image_sha256")), f"{key} reset observation")
        for t, frame in enumerate(frames):
            pos = f"{key} step {t}"
            require(frame["tick"] == t, f"{pos} clock")
            check_frame(frame, pos, stats, errors, target=None if t == n else "action")
            if t == n:
                break
            # LeRobot's Gymnasium space is [-1, 1]^7. Keep the exact values sent
            # by its evaluator, even if robosuite later limits a component.
            flags = [abs(x) > 1 for x in frame["action"]]
            outside += any(flags)
            for axis, flag in enumerate(flags):
                by_axis[axis] += flag
            fresh = t % e["n_action_steps"] == 0
            require(frame["source"] == ("inference" if fresh else "queue"), f"{pos} action queue")
            hit = ok and t == n - 1
            require(frame["terminated"] is hit and frame["reward"] == float(hit)
                    and frame["truncated"] is (t + 1 == horizon), f"{pos} native outcome")
        require((ok or n == cap) and out["failure"] == (None if ok else
                "short_test" if scope == "short_test" else "horizon") and out["reward"] == float(ok)
                and out["model_calls"] == (n + 9) // 10 and out["final"] == digest(frames[-1])
                and out["action_sha256"] == digest([s["action"] for s in frames[:-1]]), f"{key} endpoint")
        generated = [s["latency_ms"] for s in frames[:-1] if s["source"] == "inference"]
        require(isclose(out["latency_ms"], mean(generated)), f"{key} chunk latency")
        successes += ok
        steps += n
        calls += out["model_calls"]
    native = e["native"]
    rate = successes / len(trials)
    check_interval(native["pc_success_ci95"], successes, len(trials))
    require(native["n_episodes"] == len(trials) and native["n_success"] == successes
            and isclose(native["pc_success"], 100 * rate)
            and isclose(native["avg_sum_reward"], rate) and isclose(native["avg_max_reward"], rate)
            and run["metrics"] == compare(trials, cfg.methods), "Aggregate mismatch")
    return dict(task=group, scope=scope, episodes=len(trials), successes=successes, steps=steps,
                model_calls=calls, queued=steps - calls, paired_sha256=m["paired_sha256"],
                outside_unit_box=outside, outside_by_axis=by_axis,
                stats="verified" if stats else "skipped", max_abs_error=errors or None)


def compare_repeat(a, b):
    """Both inputs must first pass audit. Compare each measurement, including the terminal frame."""
    def untimed(row):
        return {k: v for k, v in row.items() if k != "latency_ms"}

    require(a["manifest"]["config"] == b["manifest"]["config"], "Repeat config differs")
    require(a["manifest"]["paired_sha256"] == b["manifest"]["paired_sha256"],
            "Repeat decisions or action sequence differ")
    x, y = a["evidence"], b["evidence"]
    require(x.get("renderer") == y.get("renderer"), "Repeat renderer differs")
    require(untimed(x["dataset"]) == untimed(y["dataset"]), "Repeat dataset inference differs")
    for u, v in zip(a["trials"], b["trials"], strict=True):
        key = u["id"]
        require(u["observation"] == v["observation"] and u["decisions"] == v["decisions"]
                and untimed(u["outcomes"]["smolvla"]) == untimed(v["outcomes"]["smolvla"]),
                f"{key} repeat decision or endpoint differs")
        for t, (p, q) in enumerate(zip(u["streams"]["smolvla"], v["streams"]["smolvla"], strict=True)):
            require(untimed(p) == untimed(q), f"{key} repeat differs at step {t}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path, help="run.json or its parent directory")
    parser.add_argument("--repeat", type=Path)
    parser.add_argument("--stats", type=Path, help="Official dataset meta/stats.json")
    parser.add_argument("--allow-short", action="store_true", help="Allow capped smoke runs")
    args = parser.parse_args(argv)

    def record(path):
        return path / "run.json" if path.is_dir() else path

    try:
        stats = load_stats(args.stats)
        first = read_config(record(args.run))
        report = audit(first, stats, args.allow_short)
        if args.repeat:
            require(not record(args.run).samefile(record(args.repeat)), "Repeat points to the same file")
            other = read_config(record(args.repeat))
            require(first != other, "Identical records including timing cannot establish a separate execution")
            repeated = audit(other, stats, args.allow_short)
            compare_repeat(first, other)
            require(report == repeated, "Repeat summary differs")
            report["repeat"] = "matched"
            sources = first["manifest"]["sources"]
            report["changed_runner_files"] = sorted(k for k in sources
                                                    if sources[k] != other["manifest"]["sources"][k])
        print(json.dumps(report, allow_nan=False))
    except (OSError, KeyError, TypeError, ValueError, IndexError, OverflowError, AttributeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
