"""CPU-only fork at the pre-grasp observation. No archived trajectory is loaded."""
from collections import deque
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
import math
import multiprocessing

import mujoco
import numpy as np

from playground import cup_policy, plans, predict, workbench
from playground.arm import Manipulate
from playground.practice import apply_answer, question
from playground.timeline import Snapshot

from .assets import DATA, directory


def configure(paths=None):
    # CLI processes use the original simulator with only these asset locations changed.
    # This keeps the small, reviewed fixtures separate from a user's larger lab install.
    previous = workbench.DEPS, predict.OUT, cup_policy.CACHE, plans.FROZEN
    target = paths or (directory().parents[1], DATA, DATA / "rua.json", DATA / "flash.json")
    workbench.DEPS, predict.OUT, cup_policy.CACHE, plans.FROZEN = target
    for fn in (workbench.workcell, predict.model, predict.limits, cup_policy.votes, plans.registry):
        fn.cache_clear()
    return previous


def fingerprint(snapshot):
    """Hash the full MuJoCo integration state and the bias used for the next control."""
    return sha256(snapshot.state.tobytes() + snapshot.bias.tobytes()).hexdigest()


def vote(scores, reverse=False):
    order = cup_policy.ACTIONS[::-1] if reverse else cup_policy.ACTIONS
    if (set(scores) != set(order) or not all(0 <= v <= 1 for v in scores.values())
            or not math.isclose(sum(scores.values()), 1, abs_tol=1e-4)):
        raise ValueError("Invalid Fast-RUA score table")
    return max(order, key=scores.get)


def select(world):
    """Resolve the recorded proposal from the observation only, before either rollout."""
    advice = cup_policy.lookup(world)
    rule = "inspect" if advice["peak"] > 1 else "reuse"
    result = dict(evidence=advice["digest"], prompt_peak=advice["peak"], jepa=rule,
                  matched=advice["matched"], mixed=rule, reason="unmatched")
    if not advice["matched"]:
        return result
    scores = cup_policy.votes()[advice["digest"]]["scores"]
    votes = {key: [vote(pair[0]), vote(pair[1], True)] for key, pair in scores.items()}
    forward, reverse = votes["with"]
    if (forward, reverse) != (advice["normal"], advice["reverse"]):
        raise ValueError("Fast-RUA scores disagree with cached winners")
    agreed = forward == reverse
    if advice["tool"] != (forward if agreed else "fallback"):
        raise ValueError("Inconsistent Fast-RUA consensus")
    result.update(scores=scores, votes=votes, mixed=forward if agreed else rule,
                  reason="agreed" if agreed else "fallback")
    return result


def fork(case, *, world_factory=Manipulate, include_history=False):
    challenge, seed = case.split("-")
    plan = plans.frozen("home")
    if plan["source"] != "flash" or plan["id"] != "protect_progress":
        raise ValueError("Expected the two recorded protect_progress votes")
    world = predict.attach(world_factory(scene="home", seed=int(seed), mode=plan["mode"], challenge=challenge))
    if world.monitor is None or "home" not in predict.limits():
        raise ValueError("Missing home JEPA model or thresholds")
    world.use_prediction = True
    world.answers = []
    window = deque(maxlen=19)
    while not question(world):
        if world.terminal or world.frame >= 120:
            raise RuntimeError(f"{case} never reached the pre-grasp question")
        world.advance()
        watch = world.monitor
        if watch.score is not None:
            window.append(watch.score / watch.limit)
    if question(world)["id"] != "cup" or len(window) != 19:
        raise RuntimeError(f"{case} stopped at the wrong question")
    decision = select(world)
    if round(min(6.0, max(window)), 3) != decision["prompt_peak"]:
        raise RuntimeError("Prediction history is misaligned")
    if include_history:
        decision["history"] = list(window)
    origin = Snapshot(world)
    return origin, dict(case=case, frame=world.frame, start=fingerprint(origin), plan=plan["id"],
                        peak=max(window), old_target_mm=cup_policy.evidence(world)["estimated_xyz_mm"],
                        **decision)


def branch(origin, action, *, capture=None):
    world = origin.restore()
    start = fingerprint(Snapshot(world))
    if start != fingerprint(origin):
        raise RuntimeError(f"{action} did not restore the exact snapshot")
    if capture is not None:
        frames = [capture(world)]
    apply_answer(world, dict(id="cup", choice=action, frame=world.frame))
    world.advance()
    if capture is not None:
        frames.append(capture(world))
    if (world.fine_checks, world.skipped_checks) != ((1, 0) if action == "inspect" else (0, 1)):
        raise RuntimeError(f"{action} did not execute the expected wrist check")
    target = [round(float(x) * 1000, 1) for x in world.est]
    while not world.terminal:
        if world.frame >= 1600 or question(world):
            raise RuntimeError(f"Unexpected stop during {action} at frame {world.frame}")
        world.advance()
        if capture is not None:
            frames.append(capture(world))
    if not math.isclose(world.d.time, world.frame / 25, abs_tol=1e-8):
        raise RuntimeError("MuJoCo time differs from the 25 Hz control clock")
    result = dict(start=start, target_mm=target, ok=world.terminal == "success",
                  end=world.frame, seconds=round(float(world.d.time), 2),
                  final=fingerprint(Snapshot(world)))
    if capture is not None:
        result["frames"] = frames
    return result


def simulate(case):
    origin, result = fork(case)
    result["paths"] = {action: branch(origin, action) for action in cup_policy.ACTIONS}
    return result


def compare(result, reference, strict):
    """Evaluate after acting. Report harmless floating-point drift separately."""
    errors, differences = [], []

    def check(keys, actual, expected, messages, prefix=""):
        for key in keys:
            if actual[key] != expected[key]:
                messages.append(f"{prefix}{key} expected {expected[key]}, got {actual[key]}")

    check(("frame",), result, reference, errors)
    check(("start", "evidence"), result, reference, differences)
    if result["prompt_peak"] != reference["peak"]:
        differences.append("The rounded JEPA signal differs from the reference")
    if not result["matched"]:
        differences.append("No exact observation match. The controller used only the JEPA threshold.")
    if result["mixed"] != reference["mixed"]:
        differences.append("Combined recommendation differs from the reference")
    for key in cup_policy.ACTIONS:
        actual, expected = result["paths"][key], reference["paths"][key]
        if actual["start"] != result["start"]:
            errors.append(f"{key} started from a different state")
        check(("ok", "end", "seconds"), actual, expected, errors, key + ".")
        check(("final",), actual, expected, differences, key + ".")
    return dict(passed=not errors and (not strict or not differences), errors=errors, differences=differences)


def run(keys, workers=1, strict=False):
    if workers > 1 and len(keys) > 1:
        with ProcessPoolExecutor(max_workers=workers, initializer=configure,
                                 mp_context=multiprocessing.get_context("spawn")) as pool:
            results = list(pool.map(simulate, keys))
    else:
        previous = configure()
        try:
            results = [simulate(key) for key in keys]
        finally:
            configure(previous)
    references = json.loads((DATA / "reference.json").read_text(encoding="utf-8"))
    groups = {}
    for row in results:
        row.update(compare(row, references[row["case"]], strict))
        group = row["case"].split("-")[0]
        counts = groups.setdefault(group, dict(n=0, reuse=0, inspect=0, jepa=0, mixed=0, matched=0))
        counts["n"] += 1
        counts["matched"] += int(row["matched"])
        for policy in ("reuse", "inspect", "jepa", "mixed"):
            action = row.get(policy, policy)
            counts[policy] += int(row["paths"][action]["ok"])
    return dict(passed=all(r["passed"] for r in results), strict=strict,
                mujoco=mujoco.__version__, numpy=np.__version__, groups=groups, cases=results)


def display(report):
    lines = ["EasyEmbodied Lab · Panda CPU experiment · Author ZZH",
             f"MuJoCo {report['mujoco']} / NumPy {report['numpy']} / control at 25 Hz",
             "Flash plan (recorded)  protect_progress    JEPA  CPU    Fast-RUA  recorded scores"]
    for row in report["cases"]:
        lines.append(f"\n{row['case']}  frame {row['frame']}  shared snapshot {row['start'][:16]}")
        lines.append(f"  JEPA peak {row['peak']:.5f}x   prompt {row['prompt_peak']:.3f}x   rule {row['jepa']}")
        if row["matched"]:
            for mode in ("without", "with"):
                votes = row["votes"][mode]
                lines.append(f"  Fast-RUA {mode} error, forward / reverse   {votes[0]} / {votes[1]}")
        lines.append(f"  Combined {row['mixed']} ({row['reason']})   old target {row['old_target_mm']} mm")
        for action, path in row["paths"].items():
            outcome = "success" if path["ok"] else "miss"
            lines.append(f"  {action:7}  {outcome:7}  frame {path['end']:4}  {path['seconds']:5.2f} s"
                         f"   target {path['target_mm']} mm")
        lines.extend("  ERROR  " + msg for msg in row["errors"])
        lines.extend("  DIFF   " + msg for msg in row["differences"])
    lines.append("\nSuccessful episodes by action or policy")
    for group, values in report["groups"].items():
        lines.append(f"  {group}  n={values['n']}   reuse {values['reuse']}   inspect {values['inspect']}"
                     f"   JEPA {values['jepa']}   combined {values['mixed']}   RUA matches {values['matched']}")
    mode = "strict" if report["strict"] else "outcome, frame and time"
    verdict = "PASS" if report["passed"] else "FAIL"
    lines.append(f"Verification ({mode})  {verdict}")
    return "\n".join(lines)
