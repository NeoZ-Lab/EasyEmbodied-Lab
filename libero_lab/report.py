"""Separate full-episode metrics from controlled, same-state interventions."""
import argparse
from collections import Counter, defaultdict
import csv
import json
import os
import re
import tempfile

import numpy as np

from libero_lab.audit import audit, read_episode
from libero_lab.budget import CallBudget
from libero_lab.pro_layout import REV, recorded_layout
from paths import DATA


def trials(tag):
    files = sorted((DATA/"experiments").glob("20*/report.json"))
    for path in files:
        trial = json.loads(path.read_text())
        if trial.get("tag") != tag:
            continue
        checked = audit(trial["group"])
        episodes = {}
        for branch, stats in zip(trial["branches"], checked["verified"]):
            meta, trace = read_episode(branch["id"])
            episodes[branch["branch"]] = (meta, trace, stats)
        yield trial, episodes


def describe(meta, trace, stats):
    condition = meta["fault"]["kind"]
    visible = next((r["step"] for r in trace if r.get("sensor_fault") or r.get("actuator_fault")), None)
    changed = [r["step"] for r in trace if bool(r.get("sensor_fault")) or (
        bool(r.get("actuator_fault")) and (
            np.max(np.abs(np.asarray(r["command"][:6]) - r["action"][:6])) > .01 or
            (r["command"][-1] > 0) != (r["action"][-1] > 0)))]
    first = meta.get("first_alarm")
    alarms = [r["step"] for r in trace if r.get("proposal") in ("S", "R")]
    detected = next((t for t in alarms if visible is not None and t >= visible), None)
    motion = [r for r in trace if r.get("tool")]
    event = meta["intervention"] or {}
    trigger = trace[event["step"]] if event else {}
    budget = meta.get("budget") or {}
    offer = budget.get("offer") or {}
    returned = next((x["step"] for x in meta["events"] if x["kind"] == "handback"), None)
    latency = meta.get("latency", {})
    rua_errors = [x["error"] for x in meta["events"] if x["kind"] == "tool_error"]
    return dict(id=meta["id"], group=meta["group"], task=meta["task"], seed=meta["seed"],
                policy=meta["policy"], monitor=meta["monitor"], gate=meta["gate"], branch=meta["branch"],
                fault=condition, first_affected_frame=visible, changed_steps=len(changed),
                first_changed_frame=changed[0] if changed else None,
                first_alarm=first, first_alarm_after=detected,
                delay=None if detected is None else detected-visible,
                premature=first is not None and visible is not None and first < visible,
                steps=meta["steps"], success=int(meta["success"]), fork=meta.get("fork_step"),
                intervention=event.get("choice"), intervention_step=event.get("step"),
                resample_pick=trigger.get("resample",{}).get("selected"),
                wall_seconds=round(meta["finished_at"]-meta["started_at"],3),
                extra_calls=meta["rua_calls"] + 3*int(event.get("choice")=="S"),
                budget_per_100=budget.get("rate"), budget_after=budget.get("after"),
                budget_unlocked=budget.get("unlocked"), confirm_order=meta.get("confirm_order",False),
                keep_on_abstain=meta.get("keep_on_abstain",False),
                kept_candidate=bool(trigger.get("kept_candidate")),
                order_checks=sum("order_check" in r for r in trace),
                order_conflicts=sum(bool(r.get("order_conflict")) for r in trace),
                declined=bool(offer and not offer["accepted"]),
                reasons=",".join(trigger.get("reasons", [])), calls=meta["rua_calls"],
                rua_steps=len(motion), tools=",".join(x["tool"] for x in meta["events"] if x["kind"] == "tool"),
                handback_step=returned, errors=len(rua_errors), error_types=",".join(rua_errors),
                policy_ms=latency.get(meta["policy"], {}).get("total_ms", 0),
                teacher_ms=latency.get("teacher", {}).get("total_ms", 0),
                rua_ms=latency.get("rua", {}).get("total_ms", 0),
                long_scores=stats["pairs"], short_scores=stats["short"],
                policy_calls=meta["policy_calls"], decoy_calls=sum("decoy" in r for r in trace),
                in_calibration=meta["in_calibration"], calibration_id=meta.get("calibration_id"))


def summarize(rows):
    good = sum(r["success"] for r in rows)
    delays = [r["delay"] for r in rows if r["delay"] is not None]
    returned = [r for r in rows if r["handback_step"] is not None]
    return dict(n=len(rows), successes=good, rate=good/len(rows), steps=sum(r["steps"] for r in rows),
                alarms=sum(r["first_alarm"] is not None for r in rows),
                disturbed=sum(r["first_affected_frame"] is not None for r in rows),
                post_alarms=len(delays), median_delay=float(np.median(delays)) if delays else None,
                early=sum(r["premature"] for r in rows),
                changed=sum(r["changed_steps"] > 0 for r in rows),
                wall_seconds=round(sum(r["wall_seconds"] for r in rows),3),
                interventions=sum(bool(r["intervention"]) for r in rows),
                declined=sum(r["declined"] for r in rows),
                order_checks=sum(r["order_checks"] for r in rows),
                order_conflicts=sum(r["order_conflicts"] for r in rows),
                kept_candidates=sum(r["kept_candidate"] for r in rows),
                takeovers=sum(r["intervention"] == "R" for r in rows),
                acted=sum(r["rua_steps"] > 0 for r in rows),
                handbacks=len(returned), success_after_handback=sum(r["success"] for r in returned),
                error_types=dict(Counter(err for r in rows for err in r["error_types"].split(",") if err)),
                service_seconds={k: round(sum(r[k+"_ms"] for r in rows)/1000,3)
                                 for k in ("policy","teacher","rua")},
                resamples=sum(r["intervention"] == "S" for r in rows),
                changed_candidates=sum(bool(r["resample_pick"]) for r in rows),
                extra_calls_per_100=round(100*sum(r["extra_calls"] for r in rows)/len(rows),2),
                policy_calls=sum(r["policy_calls"] for r in rows),
                teacher_calls=sum(r["long_scores"] for r in rows),
                decoy_calls=sum(r["decoy_calls"] for r in rows),
                rua_calls=sum(r["calls"] for r in rows), rua_steps=sum(r["rua_steps"] for r in rows),
                errors=sum(r["errors"] for r in rows), calibration_overlap=sum(r["in_calibration"] for r in rows))


def outcome(pairs):
    counts = Counter(f"{a}{b}" for a, b in pairs)
    return dict(n=len(pairs), rescued=counts["01"], harmed=counts["10"], both_fail=counts["00"],
                both_success=counts["11"], net=counts["01"]-counts["10"])


def matched_effect(matches):
    """Resample entire initial states. Conditions on one state share the same random stream."""
    by_seed = defaultdict(list)
    for v in matches:
        by_seed[v["task"], v["seed"]].append(v["adaptive"]-v["baseline"])
    counts = np.asarray([len(x) for x in by_seed.values()])
    sums = np.asarray([sum(x) for x in by_seed.values()])
    effect = outcome([(v["baseline"], v["adaptive"]) for v in matches])
    effect.update(initial_states=len(sums), change_pp=100*float(sums.sum())/len(matches))
    failures = effect["rescued"] + effect["both_fail"]
    successes = effect["harmed"] + effect["both_success"]
    effect.update(rescue_rate=effect["rescued"]/failures if failures else None,
                  harm_rate=effect["harmed"]/successes if successes else None)
    if len(sums) >= 5:
        indices = np.random.default_rng(42).integers(len(sums), size=(10000, len(sums)))
        deltas = sums[indices].sum(axis=1)/counts[indices].sum(axis=1)
        effect.update(bootstrap95_pp=(100*np.quantile(deltas, [.025, .975])).tolist())
    return effect


def clustered_tasks(matches):
    """Task-balanced estimate and leave-one-task-out sensitivity for a multi-task sweep."""
    grouped = defaultdict(list)
    for item in matches:
        grouped[item["task"]].append(item)
    records = [dict(task=task, **matched_effect(rows)) for task, rows in sorted(grouped.items())]
    effects = np.asarray([r["change_pp"] for r in records])
    summary = dict(tasks=len(records), change_pp=float(effects.mean()), by_task=records)
    if len(records) > 1:
        for row in records:
            row["without_pp"] = float((effects.sum()-row["change_pp"])/(len(records)-1))
    if len(records) >= 5:
        draws = np.random.default_rng(42).choice(effects, size=(10000, len(records)))
        summary["bootstrap95_pp"] = np.quantile(draws.mean(axis=1), [.025,.975]).tolist()
    return summary


def admissions(matches, rate, paced=False):
    """Post-hoc accounting on paired trajectories. No lookahead when admitting a request."""
    budget = CallBudget(rate,len(matches),paced=paced)
    allowed, scores = 0, []
    for item in matches:
        proposal = item["decision"]
        offer = budget.offer(proposal, item["step"]) if proposal else None
        use = bool(offer and offer["accepted"])
        budget.settle(offer, proposal if use else None, item["calls"] if use else 0)
        allowed += int(use)
        scores.append([item["baseline"], item["adaptive"] if use else item["baseline"]])
    return dict(rate=rate, capacity=budget.capacity, spent=budget.spent, admitted=allowed,
                **outcome(scores))


def ranking(positive, negative):
    """Tie-aware AUROC and non-interpolated average precision."""
    a, b = np.asarray(positive), np.asarray(negative)
    diff = a[:, None] - b[None, :]
    area = float(np.mean((diff > 0) + .5*(diff == 0)))
    ap = 0.
    for cutoff in np.unique(a):
        tp, fp = int((a >= cutoff).sum()), int((b >= cutoff).sum())
        ap += float((a == cutoff).mean()) * tp/(tp+fp)
    return dict(auroc=area, ap=ap, n=len(a),
                paired_higher=int((a>b).sum()), paired_equal=int((a==b).sum()))


def detection_scores(windows):
    """Compare the same post-onset time interval against a matched clean trajectory."""
    by_condition = defaultdict(list)
    for condition, trials_by_seed in windows.items():
        if condition == "none":
            continue
        for seed, disturbed in trials_by_seed.items():
            reference = windows.get("none", {}).get(seed)
            if reference is None:
                continue
            for signal in disturbed.keys() & reference.keys():
                by_condition[(condition,signal)].append((disturbed[signal], reference[signal]))
    return [dict(fault=fault, signal=signal, **ranking(*zip(*values)))
            for (fault, signal), values in sorted(by_condition.items())]


def fixed_window(meta, trace):
    # Evaluate detection on uninterrupted controls. Never condition on a later
    # intervention, task failure, choice of tool or whether a signal crossed a threshold.
    start = meta["fault"]["start"]
    boundaries = [row["signals"] for row in trace if row.get("decision") and
                  start < row["step"] <= start+20]
    if len(boundaries) != 4:
        return {}
    return {k: max(s[k] for s in boundaries) for k in ("e31", "p90", "e5", "motion", "grip", "overlap")
            if all(s.get(k) is not None for s in boundaries)}


def key(meta):
    return (meta["task"], meta["trial"], meta["policy"], meta["renderer"], meta["fast_preview"], meta["decoy"] if "decoy" in meta else None,
            json.dumps(meta["fault"], sort_keys=True))


def weights(meta):
    """Allow device placement to differ, but require the same policy and teacher."""
    return {k: {f: v.get(f) for f in ("model", "repo", "revision", "openpi_revision", "dtype")}
            for k,v in meta["models"].items() if k in (meta["policy"], "teacher")}


def publish(path, payload):
    # The web process may be reading the previous completed report.
    handle = tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, prefix=".", delete=False, newline="")
    try:
        with handle as out:
            if isinstance(payload, str):
                out.write(payload)
            else:
                writer = csv.DictWriter(out, fieldnames=payload[0].keys())
                writer.writeheader()
                writer.writerows(payload)
        os.replace(handle.name, path)
    finally:
        if os.path.exists(handle.name):
            os.unlink(handle.name)


def generate(tag, reference=None):
    folder = DATA/"reports"/tag
    folder.mkdir(parents=True, exist_ok=True)
    control = {}
    if reference:
        for _, eps in trials(reference):
            if "live" not in eps:
                raise ValueError("Use complete runs for reference comparison")
            m, rows, _ = eps["live"]
            if m["intervention"] or key(m) in control:
                raise ValueError("Reference must contain one uninterrupted control per trial")
            control[key(m)] = (m, rows)
    groups = defaultdict(list)
    pairs = defaultdict(list)
    latencies = defaultdict(list)
    matches = []
    windows = defaultdict(dict)
    episodes = []
    ledger = None
    budgeted = 0
    seen = set()
    layouts = set()
    for trial, eps in trials(tag):
        principal = eps["live" if "live" in eps else "C"][0]
        layouts.add(recorded_layout(principal))
        if len(layouts)>1:
            raise ValueError("Use separate experiment labels for standard and LIBERO-Pro swap")
        identity = key(principal)
        if identity in seen:
            raise ValueError("Repeated trial key in one label. Use distinct tags per experiment.")
        seen.add(identity)
        for b, (meta, trace, stats) in eps.items():
            row = describe(meta, trace, stats)
            if "budget" in meta:
                record = meta["budget"]
                if ledger is None:
                    ledger = CallBudget(record["rate"],record["episodes"],paced=record.get("paced",False))
                ledger.restore(record, row["intervention"], row["calls"])
                budgeted += 1
            episodes.append(row)
            if b == "live" and meta["monitor"] == "observe":
                matched_key = (meta["task"], meta["trial"], meta["fault"]["start"], meta["policy"],
                               meta["calibration_id"], meta["fast_preview"])
                windows[row["fault"]][matched_key] = fixed_window(meta, trace)
            groups[(row["fault"], b)].append(row)
            for record in trace:
                if record.get("shared_prefix"):
                    continue
                if "timing" in record:
                    latencies["policy"].append(record["timing"]["total_ms"])
                if "fresh" in record:
                    latencies["policy"].append(record["fresh"]["timing"]["total_ms"])
                if "resample" in record:
                    latencies["resample_three"].append(record["resample"]["extra_ms"])
                if "decoy" in record:
                    latencies["decoy"].append(record["decoy"]["total_ms"])
                if "rua" in record:
                    latencies["rua"].append(record["rua"]["total_ms"])
                if "order_check" in record:
                    latencies["rua"].append(record["order_check"]["total_ms"])
                signals = record.get("signals", {})
                if signals.get("due") == record["step"]:
                    latencies["teacher"].append(signals["teacher_total_ms"])
            if b in ("R", "S", "A"):
                base = int(eps["C"][0]["success"])
                pairs[(row["fault"], b)].append([base, row["success"]])
            if reference and b == "live":
                if identity not in control:
                    raise ValueError(f"Reference missing for {row['id']}")
                ref, older = control[identity]
                if (ref.get("calibration_id") != row["calibration_id"] or
                        ref["horizon"] != meta["horizon"] or ref["instruction"] != meta["instruction"]
                        or weights(ref) != weights(meta)):
                    raise ValueError("Paired model, calibration, task or horizon does not match")
                end = row["intervention_step"]
                if end is None or row["kept_candidate"]:
                    end = max(len(trace), len(older))-1
                if row["kept_candidate"] and (meta["digest"] != ref["digest"] or
                        meta["success"] != ref["success"] or meta["policy_calls"] != ref["policy_calls"]):
                    raise ValueError(f"Abstention changed the original trajectory for {row['id']}")
                if ([r["signature"] for r in trace[:end+1]] != [r["signature"] for r in older[:end+1]]):
                    raise ValueError(f"Nonidentical prefix for {row['id']}")
                # Compare the proposed action as well as the attained state at the fork.
                if any(r.get("proposal_hash") != a.get("proposal_hash") for r, a in zip(
                        trace[:end+1], older[:end+1])):
                    raise ValueError(f"Counterfactual policy changed before intervention for {row['id']}")
                pairs[(row["fault"], "live")].append([int(ref["success"]), row["success"]])
                matches.append(dict(task=row["task"], seed=row["seed"], fault=row["fault"],
                                    control_id=ref["id"], episode_id=row["id"], prefix_through=end,
                                    baseline=int(ref["success"]), adaptive=row["success"],
                                    difference=row["success"]-int(ref["success"]),
                                    control_steps=ref["steps"], adaptive_steps=row["steps"],
                                    step_delta=row["steps"]-ref["steps"],
                                    control_wall_s=round(ref["finished_at"]-ref["started_at"],3),
                                    adaptive_wall_s=row["wall_seconds"],
                                    decision=row["intervention"], step=row["intervention_step"],
                                    calls=row["calls"], declined=row["declined"],
                                    kept_candidate=row["kept_candidate"],
                                    order_conflicts=row["order_conflicts"], order_checks=row["order_checks"],
                                    reasons=row["reasons"], tools=row["tools"], errors=row["errors"]))
            elif reference:
                raise ValueError("Cannot pool conditional forks with full episode comparisons")
    if not episodes:
        raise ValueError("No completed groups for this tag")
    if reference and set(control) != seen:
        raise ValueError("Reference contains unmatched trials. Compare complete cohorts only.")
    if ledger and not ledger.episodes == budgeted == len(episodes):
        raise ValueError("Incomplete or mixed budgeted cohort")
    by_condition = [dict(fault=f, branch=b, **summarize(v)) for (f,b),v in sorted(groups.items())]
    contrasts = [dict(fault=f, branch=b, **outcome(v)) for (f,b),v in sorted(pairs.items())]
    totals = {b: summarize([e for e in episodes if e["branch"] == b]) for b in sorted({e["branch"] for e in episodes})}
    timings = {k: dict(n=len(values), median=float(np.median(values)), p95=float(np.quantile(values,.95)),
                       max=float(max(values))) for k,values in latencies.items() if values}
    detection = detection_scores(windows)
    summary = dict(tag=tag, reference=reference, trials=len(seen), recordings=len(episodes),
                   gates=sorted({r["gate"] for r in episodes}), monitors=sorted({r["monitor"] for r in episodes}),
                   totals=totals, groups=by_condition, paired=contrasts, observed_latency_ms=timings,
                   detection=detection)
    if layouts=={"swap"}:
        summary["layout"]="swap"
        summary["dataset_revision"]=REV
    if ledger:
        summary["budget"] = dict(rate=ledger.rate, capacity=ledger.capacity, spent=ledger.spent, paced=ledger.paced)
    elif matches:
        summary["offline_admission"] = [admissions(matches, rate) for rate in (5,10,20)]
        summary["offline_paced"] = [admissions(matches, rate, paced=True) for rate in (5,10,20)]
    if matches:
        summary["matched"] = matched_effect(matches)
        summary["task_balanced"] = clustered_tasks(matches)
        summary["matched"].update(
            total_step_delta=sum(r["step_delta"] for r in matches),
            total_wall_delta_s=round(sum(r["adaptive_wall_s"]-r["control_wall_s"] for r in matches),3),
            same_outcome_step_delta=sum(r["step_delta"] for r in matches if not r["difference"]))
        publish(folder/"pairs.csv", matches)
    publish(folder/"episodes.csv", episodes)
    summary["confirm_order"] = any(e["confirm_order"] for e in episodes)
    summary["keep_on_abstain"] = any(e["keep_on_abstain"] for e in episodes)
    from libero_lab.report_text import render
    publish(folder/"summary.md", render(summary))
    publish(folder/"summary.zh-CN.md", render(summary, zh=True))
    publish(folder/"summary.json", json.dumps(summary, indent=2, ensure_ascii=False, allow_nan=False))
    return summary


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--tag", required=True)
    p.add_argument("--reference", help="Optional non-intervening full-episode tag to pair with")
    args = p.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,72}", args.tag):
        p.error("Invalid experiment name")
    result = generate(args.tag, args.reference)
    print(json.dumps(result["totals"], indent=2))
    print(DATA/"reports"/args.tag/"summary.md")
