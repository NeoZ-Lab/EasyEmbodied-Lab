"""Compare the task adapters with independently executed native CPU controls. Author ZZH."""
from __future__ import annotations

import argparse
from importlib.util import find_spec
from itertools import zip_longest
import json
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from easyembodied.config import EXAMPLES, read_config, require, resolve
from easyembodied.records import digest, execute
from panda_lab import assets, runtime


def unavailable(task):
    missing = [pkg for pkg in ("numpy", "mujoco") if find_spec(pkg) is None]
    if missing:
        return "Missing " + ", ".join(missing)
    if task == "panda":
        if not (assets.directory() / "panda.xml").is_file():
            return "Missing Panda model. Run python -m panda_lab fetch"
    else:
        from paths import DATA
        if not (DATA / "playground/deps/unitree_rl_gym/resources/robots/g1_description/g1_23dof.xml").is_file():
            return "Missing Studio G1 model. Check EMBODIED_DATA and the Studio dependencies"


def _panda_panel(mode):
    config = read_config(EXAMPLES / "panda-panel.json")
    config["parameters"]["prediction"] = mode
    if mode != "control":
        config["methods"] = ["reuse", "inspect", "visual"]
    return {r["id"]: r for r in execute(resolve(config))["trials"]}


def _panda_case(key, panels, reference, old):
    from playground.spec import HORIZON

    origin, legacy = old.fork(key, include_history=True)
    stimulus = old.cup_policy.evidence(origin.restore())
    legacy["paths"] = {a: old.branch(origin, a) for a in ("reuse", "inspect")}
    archived = old.compare(legacy, reference, strict=True)
    rows = [p[key] for p in panels]
    off, monitor, ctrl = rows
    obs, signals = ctrl["observation"], ctrl["signals"]
    physical = dict(obs, ratio=None, prompt_peak=None)
    ticks = list(range(legacy["frame"] - 18, legacy["frame"] + 1))
    checks = {
        "opportunity": all(r["tick"] == legacy["frame"] and r["start"] == legacy["start"]
                           and r["family"] == ctrl["family"] for r in rows),
        "branches": all(r["outcomes"] == legacy["paths"] for r in rows),
        "sensors": off["observation"] == monitor["observation"] == physical
                   and list(obs["wrist_rgb332"]) == stimulus["views"]
                   and ctrl["legacy_image_ages"] == stimulus["image_ages"]
                   and list(obs["wrist_age"]) == [age - 1 for age in stimulus["image_ages"]]
                   and obs["estimate_age"] == 21
                   and obs["size"] == stimulus["wrist_size"]
                   and all(r["wrist_sha256"] == digest(stimulus["views"]) for r in rows)
                   and [s["tick"] for s in obs["history"]] == ticks
                   and [round(x, 1) for x in obs["estimated_mm"]] == legacy["old_target_mm"],
        "isolation": not off["signals"] and off["advice"] is monitor["advice"] is None
                     and monitor["signals"] == signals,
        "score": [s["ratio"] for s in signals] == legacy["history"]
                 and [s["legacy"] for s in signals] == stimulus["scores"]
                 and [s["tick"] for s in signals] == ticks
                 and all(s["origin"] == s["tick"] - HORIZON["home"]
                         and s["ratio"] == s["error"] / s["threshold"]
                         and s["legacy"] == round(min(6, s["ratio"]), 3)
                         and s["clipped"] == (s["ratio"] > 6) for s in signals)
                 and obs["ratio"] == legacy["peak"] and obs["prompt_peak"] == legacy["prompt_peak"],
        "votes": ctrl["advice"] == {k: legacy[k] for k in
                  ("evidence", "prompt_peak", "jepa", "matched", "mixed", "reason", "scores", "votes")
                  if k in legacy},
        "selection": all(ctrl["decisions"][a]["action"] == a for a in ("reuse", "inspect"))
                     and all(ctrl["decisions"][k]["action"] == legacy[k] for k in ("jepa", "mixed"))
                     and ctrl["decisions"]["raw_peak"]["action"] == ("inspect" if legacy["peak"] > 1 else "reuse")
                     and all(off["decisions"][k] == monitor["decisions"][k] == ctrl["decisions"][k]
                             for k in ("reuse", "inspect", "visual")),
    }
    return dict(id=key, differences=[name for name, ok in checks.items() if not ok],
                archived=archived, frame=legacy["frame"], start=legacy["start"],
                paths=legacy["paths"], peak=legacy["peak"], prompt_peak=legacy["prompt_peak"],
                clipped_readings=sum(s["clipped"] for s in signals),
                votes=legacy.get("votes"), displacement_mm=obs["displacement_mm"],
                choices={k: v["action"] for k, v in ctrl["decisions"].items()})


def panda():
    from panda_lab import experiment as old

    modes = ("off", "monitor", "control")
    panels = [_panda_panel(m) for m in modes]
    reference = json.loads((assets.DATA / "reference.json").read_text(encoding="utf-8"))
    require(len(reference) == 48 and all(p.keys() == reference.keys() for p in panels), "Incomplete Panda panel")
    previous = old.configure()
    try:
        cases = [_panda_case(k, panels, ref, old) for k, ref in reference.items()]
    finally:
        old.configure(previous)
    off = panels[0]
    pairs = [(off[k], off[k.replace("normal-", "shift-")]) for k in off if k.startswith("normal-")]
    require(len(pairs) == 24 and all(a["family"] == b["family"] for a, b in pairs), "Unpaired resets")
    summary = dict(seeds=len(pairs), decisions=len(cases) * len(modes),
                   branches=len(cases) * len(modes) * 2, clipped_peaks=sum(c["peak"] > 6 for c in cases),
                   clipped_readings=sum(c["clipped_readings"] for c in cases),
                   archived_exact=sum(c["archived"]["passed"] for c in cases),
                   identical_wrist=sum(a["wrist_sha256"] == b["wrist_sha256"] for a, b in pairs),
                   depth_separated=sum(a["decisions"]["visual"]["action"] == "reuse" and
                                       b["decisions"]["visual"]["action"] == "inspect" for a, b in pairs),
                   visual_successes=sum(r["outcomes"][r["decisions"]["visual"]["action"]]["ok"]
                                        for r in off.values()))
    return dict(summary=summary, modes=modes, cases=cases)


def _legacy_piano(melody, step, delay, method):
    """An independent Studio rollout. Read measured joints by name before each control."""
    from easyembodied.piano import fingerprint
    from playground.catalog import create

    phrase = {"step": step, "columns": [1 << (5 + int(i)) for i in melody]}
    w = create("piano", 0, method, "custom", phrase=phrase)
    if delay:
        w.faults = {3: delay}
    start = fingerprint(w)
    keys = [w.d.joint(f"note{n}") for n in (72, 74, 76, 77, 79)]
    fingers = [w.d.joint(f"mcp{j}") for j in range(5, 10)]
    notes = {t: finger - 5 for t, finger, _ in w.notes}
    trace = []
    while True:
        require(w.frame <= w.duration, "Studio piano did not terminate")
        phase = (w.frame + 1 - w.start) % step
        onset = w.frame + 1 - phase
        obs = dict(tick=w.frame, step=step, phase=phase, current=notes.get(onset),
                   next_key=notes.get(onset + step), angle_rad=tuple(j.qpos[0] for j in keys),
                   speed_rad_s=tuple(j.qvel[0] for j in keys), finger_rad=tuple(j.qpos[0] for j in fingers),
                   previous=tuple(int(x) for x in w.intended[5:]))
        trace.append(dict(observation=obs))
        if w.terminal:
            break
        w.advance()
        trace[-1].update(intent=w.intended[5:].astype(int).tolist(),
                         applied=w.last_order[5:].astype(int).tolist(),
                         onsets=[note for t, note in w.onsets if t == w.frame])
    result = dict(ok=w.terminal == "success", end=w.frame, seconds=w.frame / 25, start=start,
                  final=fingerprint(w), onsets=w.onsets, injected=w.injected, recovered=len(w.recover),
                  intended_sha256=digest([s["intent"] for s in trace[:-1]]),
                  action_sha256=digest([s["applied"] for s in trace[:-1]]), **w.stats())
    return result, trace


def piano():
    config = read_config("piano")
    config["parameters"]["steps"] = [6, 8, 10, 12]
    cfg = resolve(config)
    rows = {r["id"]: r for r in execute(cfg)["trials"]}
    cases = []
    for step in cfg.parameters.steps:
        for name, delay in (("clean", 0), ("delay2", 2), ("delay6", 6)):
            row = rows[f"{name}-{step}-0"]
            for method in ("auto", "direct", "retry"):
                expected, trace = _legacy_piano(cfg.parameters.melody, step, delay, method)
                actual, stream = row["outcomes"][method], row["streams"][method]
                differences = [k for k, v in expected.items() if actual[k] != v]
                if row["score"] != [[32 + i * step, int(n)] for i, n in enumerate(cfg.parameters.melody)]:
                    differences.append("score")
                if row["disturbance"] != ([[32 + 3 * step, delay]] if delay else []):
                    differences.append("disturbance")
                mismatched = [t for t, (a, b) in enumerate(zip_longest(stream, trace)) if a != b]
                if mismatched:
                    differences.append("trace")
                cases.append(dict(id=row["id"], method=method, differences=differences,
                                  ticks=mismatched, controls=expected["end"], observations=len(stream),
                                  stream_sha256=digest(stream), start=actual["start"], final=actual["final"],
                                  f1=actual["f1"], onsets=actual["onsets"]))
    require(len(rows) == 12 and len(cases) == 36, "Incomplete piano panel")
    summary = dict(episodes=len(cases), controls=sum(c["controls"] for c in cases),
                   observations=sum(c["observations"] for c in cases),
                   mismatched_ticks=sum(len(c["ticks"]) for c in cases))
    return dict(summary=summary, cases=cases)


def main():
    tasks = {"panda": panda, "piano": piano}
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--task", choices=("all", *tasks), default="all")
    p.add_argument("--json", action="store_true", help="Print compact per-case evidence")
    p.add_argument("--require-all", action="store_true", help="Return nonzero on a skipped task")
    args = p.parse_args()
    result = dict(author="ZZH", versions=runtime.versions(), skipped={}, tasks={})
    for name, run in tasks.items():
        if args.task not in ("all", name):
            continue
        reason = unavailable(name)
        if reason:
            result["skipped"][name] = reason
            continue
        record = result["tasks"][name] = run()
        record["passed"] = not any(c["differences"] for c in record["cases"])
    if args.json:
        print(json.dumps(result, allow_nan=False, sort_keys=True))
    else:
        print("EasyEmbodied Lab · Native vs adapter · Author ZZH", result["versions"])
        for name, reason in result["skipped"].items():
            print(name, "SKIP", reason)
        for name, data in result["tasks"].items():
            print(name, "PASS" if data["passed"] else "FAIL", data["summary"])
            for case in data["cases"]:
                if case["differences"]:
                    print(case["id"], case.get("method", ""), case["differences"])
    return int(any(not d["passed"] for d in result["tasks"].values())
               or (args.require_all and bool(result["skipped"])))


if __name__ == "__main__":
    raise SystemExit(main())
