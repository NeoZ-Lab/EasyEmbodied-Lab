"""Audit complete trials including command alignment, branch attribution and optional MuJoCo replay."""
import argparse
import hashlib
import json
import os
import re

import numpy as np

from libero_lab.control import Disturbance, array_hash, execute_tool, sampling_key, reversed_options
from libero_lab.budget import CallBudget
from libero_lab.monitor import Monitor, Predictor, robot
from paths import DATA, EPISODES
from libero_lab.pro_layout import recorded_layout


ID = re.compile(r"20[0-9]{6}T[0-9]{6}Z-[0-9a-f]{10}")


def read_episode(uid):
    if not ID.fullmatch(uid):
        raise ValueError("Invalid recording ID")
    folder = EPISODES/uid
    meta = json.loads((folder/"meta.json").read_text())
    trace = [json.loads(row) for row in (folder/"trace.jsonl").read_text().splitlines()]
    if meta["id"] != uid or len(trace) != meta["frames"]:
        raise ValueError(f"Archive mismatch: {uid}")
    return meta, trace


def verify_decisions(meta, trace, folder, features):
    """Recompute five-step residuals and routing from the recorded inputs, offline."""
    calibration = meta["calibration_id"]
    if not re.fullmatch("[0-9a-f]{64}", calibration):
        raise ValueError("Invalid calibration ID")
    predictor = Predictor.load(DATA/"calibrations"/(calibration+".npz"))
    assert predictor.meta["id"] == calibration
    features = {name: features[name] for name in features.files}
    accepted = {int(t): i for i, t in enumerate(features["t"])}
    codes = predictor.project(features["z"], features["q"])
    decision = {}
    if meta["intervention"]:
        with np.load(folder/"intervention.npz", allow_pickle=False) as v:
            decision = {k: v[k] for k in v.files}
        assert int(decision["t"]) == meta["intervention"]["step"]
    gate = Monitor(predictor, meta["gate"])
    first_alarm = segment = None
    measured = 0
    intervened = False
    budget = meta.get("budget")
    allowance = (CallBudget(budget["rate"], budget["episodes"], budget["before"],
                            budget.get("paced",False),budget.get("completed",0)) if budget else None)
    offered = None
    for row in trace:
        if "decision" not in row:
            continue
        t, signals = row["step"], row["signals"]
        assert signals["limits"] == predictor.meta["limits"]
        if segment != signals["segment"]:
            gate.invalidate()
        if "due5" in signals:
            src = accepted[t-5]
            assert features["segment"][src] == signals["segment"]
            current = (predictor.project(decision["z"], decision["q"]) if row["decision"] in ("S", "R")
                       else codes[accepted[t]])
            recent = [codes[j] for j in range(max(0, src-2), src+1)
                      if features["segment"][j] == signals["segment"]]
            expected = predictor.predict(recent, robot(features["state"][src]), features["actions"][src])
            errors, correction = predictor.measure(expected, current, robot(row["state"]))
            for k, value in errors.items():
                assert abs(signals[k]-value) < 1e-8, (meta["id"], t, k, value, signals[k])
            if row["decision"] in ("S", "R"):
                np.testing.assert_allclose(decision["correction"], correction, atol=1e-8)
            measured += 1
        else:
            assert t == 0 or row.get("handback")
        check = dict(signals)
        assert signals.get("scored_at", 0) <= signals["decided_at"] <= row["timestamp"]
        assert signals.get("scored5_at", 0) <= signals["decided_at"]
        proposal, reasons = gate.recommend(check)
        assert row["proposal"] == proposal and row["reasons"] == reasons
        assert check["streak"] == signals["streak"] and check["ratios"] == signals["ratios"]
        if first_alarm is None and proposal != "C":
            first_alarm = t
        if meta["branch"] == "live":
            enabled = (meta["monitor"] == "adaptive" and not intervened and offered is None
                       and meta["horizon"]-t >= 20)
            if enabled and allowance and proposal != "C":
                offered = allowance.offer(proposal, t)
                assert row["budget_offer"] == offered
                enabled = offered["accepted"]
            else:
                assert "budget_offer" not in row
            assert row["decision"] == (proposal if enabled else "C")
        segment = signals["segment"]
        if row["decision"] in ("S", "R"):
            assert not intervened and array_hash(decision["actions"]) == row["proposal_hash"]
            np.testing.assert_array_equal(decision["state"], row["state"])
            intervened = True
    assert first_alarm == meta["first_alarm"]
    if allowance:
        picked = (meta["intervention"] or {}).get("choice")
        assert allowance.settle(offered,picked,meta["rua_calls"]) == budget
    return measured


def selected_tool(result):
    options = {v["letter"]: v for v in result["options"]}
    assert len(options) == len(result["options"]) == len({v["tool"] for v in options.values()})
    assert set(options) == set(result["scores"])
    values = list(result["scores"].values())
    assert np.isfinite(values).all() and min(values) >= 0 and abs(sum(values)-1) <= 1e-4
    assert result["choice"] == max(result["scores"], key=result["scores"].get)
    return options[result["choice"]]


def check_episode(meta, trace):
    uid = meta["id"]
    disturbance = Disturbance(**meta["fault"])
    digest = hashlib.sha256()
    n_long, n_short, active, tool_steps, calls = 0, 0, 0, 0, 0
    policy_calls, tool_end, selected = 0, 0, None
    proposal = []
    for t, row in enumerate(trace):
        assert row["episode"] == uid and row["step"] == t
        assert row["video_time"] == t/meta["video_fps"] and row["done"] == (t == meta["steps"])
        digest.update(row["signature"].encode())
        if t:
            decoy = trace[t-1-(t-1)%5].get("decoy")
            expected, label = disturbance.actuate(t-1, row["command"],
                                                   decoy["actions"][(t-1)%5] if decoy else None)
            assert row["actuator_fault"] == label
            np.testing.assert_array_equal(expected, row["action"])
            if proposal:
                np.testing.assert_allclose(proposal.pop(0), row["command"], atol=5.1e-6, rtol=0)
        assert bool(row["sensor_fault"]) == (disturbance.kind == "occlude" and disturbance.active(t))
        if row.get("decision"):
            assert t % 5 == 0 and row["decision"] in ("C", "S", "R")
            draw = 4 if row.get("handback") and not row.get("fresh") and not row.get("kept_candidate") else 0
            assert row["key"] == sampling_key(meta["trial"], t, draw)
            policy_calls += 1 + int("fresh" in row) + 3*int(row["decision"] == "S")
        assert ("order_conflict" in row) == ("order_check" in row)
        if "order_check" in row:
            assert "rua" in row and not row.get("rua_error")
        if "rua" in row:
            result = row["rua"]
            selected = selected_tool(result)
            motion = selected["tool"] != "handback"
            if meta.get("confirm_order") and motion:
                assert row["decision"] == "R"
                if row.get("rua_error"):
                    motion = False
                else:
                    review = row["order_check"]
                    assert review["options"] == reversed_options(result["options"])
                    alternative = selected_tool(review)
                    assert row["order_conflict"] == (alternative["tool"] != selected["tool"])
                    motion = not row["order_conflict"]
            else:
                assert "order_check" not in row and "rua_error" not in row
            assert motion != bool(row.get("handback"))
            assert np.linalg.norm(np.asarray(selected["target"]) - row["state"][:3]) <= .11501
            assert t >= tool_end and 0 <= selected["steps"] <= 40 - tool_steps
            tool_end = t + (selected["steps"] if motion else 0)
            if not motion:
                assert "tool" not in row
        if row.get("controller") == "rua":
            assert row.get("tool") == selected and t < tool_end and not proposal
            assert t+1 < len(trace)
            np.testing.assert_allclose(execute_tool(selected, row["state"]), trace[t+1]["command"], atol=1e-10)
            tool_steps += 1
        elif not row["done"]:
            assert t >= tool_end
        calls += sum(k in row for k in ("rua","order_check","rua_error"))
        if row.get("decision") in ("R", "S"):
            active += 1
            assert not proposal
        if row.get("decision") == "S":
            samples = row["resample"]
            assert len(samples["hashes"]) == 4 and samples["hashes"][0] == row["proposal_hash"]
            assert samples["hashes"][samples["selected"]] == row["block_hash"]
            assert samples["keys"] == [sampling_key(meta["trial"], t, i) for i in range(4)]
            scores = samples["distances"]
            assert samples["selected"] == (0 if scores[0] is None else int(np.argmin(scores)))
        if row.get("decision") == "C":
            assert row["proposal_hash"] == row["block_hash"]
        kept = bool(row.get("handback") and meta.get("keep_on_abstain") and tool_steps == 0)
        assert bool(row.get("kept_candidate")) == kept
        if kept:
            assert row["decision"] == "R" and row["controller"] == meta["policy"]
            assert row["block_hash"] == row["proposal_hash"]
            assert not {"fresh","fresh_key","fresh_hash","discarded","tool"}.intersection(row)
            if meta["monitor"] != "off":
                assert row["segment"] == row["signals"]["segment"]
        elif row.get("handback"):
            assert row["fresh_key"] == sampling_key(meta["trial"], t, 4) and not proposal
            assert row["fresh_hash"] == row.get("fresh", row)["block_hash"]
        if row.get("block") or row.get("fresh"):
            assert not proposal
            proposal = row.get("fresh", row)["block"][:5]
        signals = row.get("signals", {})
        if "e31" in signals:
            src, due = signals["issued"], signals["due"]
            assert src + 31 == due and due <= t < due+5 and trace[src]["forecast_due"] == due
            assert trace[src]["segment"] == signals["segment"]
            assert 0 <= signals["e31"] <= 2 and 0 <= signals["p90"] <= 2
            assert signals["issued_at"] <= signals["collected_at"] <= signals["scored_at"] <= row["timestamp"]
            if t == due:
                n_long += 1
        if "due5" in signals:
            assert signals["source5"]+5 == t == signals["due5"]
            assert signals["issued5_at"] <= signals["scored5_at"] <= row["timestamp"]
            n_short += 1
    assert trace[-1]["success"] == meta["success"]
    assert trace[-1]["step"] <= meta["horizon"] and digest.hexdigest() == meta["digest"]
    assert active <= 1 and calls == meta["rua_calls"] <= 2 and tool_steps == meta["rua_steps"] <= 40
    assert (meta["intervention"] is not None) == bool(active)
    if meta["policy"] != "scripted_ground_truth":
        assert policy_calls == meta["policy_calls"]
        with np.load(EPISODES/uid/"features.npz", allow_pickle=False) as saved:
            assert len(saved["t"]) == len(saved["z"]) and saved["actions"].shape[1:] == (10, 7)
            actions = saved["actions"]
            for j, t in enumerate(saved["t"]):
                row = trace[t]
                assert array_hash(actions[j]) == row.get("fresh", row)["block_hash"]
            if meta.get("calibration_id"):
                assert verify_decisions(meta, trace, EPISODES/uid, saved) == n_short
    return dict(episode=uid, frames=len(trace), pairs=n_long, short=n_short, calls=calls, rua_steps=tool_steps)


def replay(group, meta, trace):
    os.environ["EMBODIED_FAST_PREVIEW"] = "1" if meta["fast_preview"] else "0"
    os.environ["EMBODIED_RENDERER"] = meta["renderer"]
    from libero_lab.sim import Simulation
    from libero_lab.experiment import signature
    from libero_lab.snapshot import replay_state, fingerprint

    disturbance = Disturbance(**meta["fault"])
    sim = Simulation(seed=meta["seed"], task_id=int(meta["task"].rsplit("t",1)[1]), size=meta["camera_size"],
                     layout=recorded_layout(meta))
    try:
        if meta.get("fork_hash"):
            v = replay_state(sim, group/"fork.npz")
            assert fingerprint(sim) == meta["fork_hash"]
        else:
            v = sim.reset(meta["seed"], scripted=meta["policy"] == "scripted_ground_truth")
        for t in range(v["step"], len(trace)):
            if t != v["step"]:
                v = sim.step_external(trace[t]["action"], trace[t]["phase"])
            visible, _ = disturbance.sense(v)
            if signature(visible, fingerprint(sim)) != trace[t]["signature"]:
                raise ValueError(f"Replay diverged at {meta['id']} step {t}")
        assert v["done"] and v["success"] == meta["success"]
    finally:
        sim.close()


def audit(group, physical=False):
    if not __debug__:
        raise RuntimeError("Audit requires Python assertions. Remove -O or PYTHONOPTIMIZE.")
    if not ID.fullmatch(group):
        raise ValueError("Expected a trial ID")
    folder = DATA/"experiments"/group
    report = json.loads((folder/"report.json").read_text())
    fork = report["fork_step"]
    if fork:
        with np.load(folder/"fork.npz", allow_pickle=False) as snapshot:
            assert len(snapshot["applied"]) == fork
            assert hashlib.sha256(snapshot["integration"].tobytes()).hexdigest() == report["state"]
            assert str(snapshot["sha256"]) == report["state"]
    results = []
    common, proposal = None, None
    for branch in report["branches"]:
        meta, trace = read_episode(branch["id"])
        recorded_layout(meta)
        assert report["task"]==meta["task"]
        assert meta["digest"] == branch["digest"] and meta["group"] == group and meta["success"] == branch["success"]
        if fork:
            assert trace[fork]["at_fork"] and meta["fork_hash"] == report["state"]
            prefix = [row["signature"] for row in trace[:fork+1]]
            if common is None:
                common, proposal = prefix, trace[fork].get("proposal_hash")
            assert common == prefix and proposal == trace[fork].get("proposal_hash")
        results.append(check_episode(meta, trace))
        if physical:
            replay(folder, meta, trace)
    if "A" in {r["branch"] for r in report["branches"]}:
        digests = {r["branch"]: r["digest"] for r in report["branches"]}
        assert digests["C"] == digests["A"] and report["aa_match"] is True
    assert report["aa_match"] is not False
    return dict(group=group, fork=fork, aa=report["aa_match"], verified=results, physical=physical)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("groups", nargs="*")
    parser.add_argument("--replay", action="store_true", help="Physically replay every archived simulation branch")
    parser.add_argument("--tag")
    args = parser.parse_args()
    ids = list(args.groups)
    if args.tag:
        ids.extend(path.parent.name for path in sorted((DATA/"experiments").glob("20*/report.json"))
                   if json.loads(path.read_text()).get("tag") == args.tag)
    if not ids:
        parser.error("Specify a trial ID or a tag with completed trials")
    for group in dict.fromkeys(ids):
        print(json.dumps(audit(group, args.replay)), flush=True)
