"""Paired statistics. Keep predicting reuse failure separate from successful intervention."""
from __future__ import annotations

from collections import defaultdict
from random import Random
from statistics import fmean

from .design import (DEVELOPMENT, HELD_OUT, REVERSED, VIEWS, check, digest, file_hash,
                     protocol, read, write)

PREDICTORS = (*VIEWS, REVERSED, "prior")


def percentile(values, p):
    items = sorted(values)
    idx = (len(items) - 1) * p / 100
    k = int(idx)
    return items[k] + (items[min(k + 1, len(items) - 1)] - items[k]) * (idx - k)


def paired_interval(families, differences, spec):
    group = defaultdict(list)
    for k, delta in zip(families, differences, strict=True):
        group[k].append(delta)
    check(group and len({len(v) for v in group.values()}) == 1, "Unbalanced family counts")
    means = [fmean(g) for g in group.values()]
    rng = Random(spec["seed"])
    boot = [fmean(rng.choices(means, k=len(means))) for _ in range(spec["draws"])]
    return dict(delta=fmean(means), ci95=[percentile(boot, p) for p in spec["percentiles"]])


def _case(row, prediction, key):
    paths = row["outcomes"]
    failed = not paths["reuse"]["ok"]
    action = key if key in paths else prediction["actions"][key]
    inspect = action == "inspect"
    success = paths[action]["ok"]
    out = dict(action=action, success=success, inspect=inspect,
               rescue=failed and success, harm=not failed and not success,
               missed=failed and not inspect, extra=not failed and inspect)
    if key in PREDICTORS:
        out["brier"] = (prediction["scores"][key] - failed) ** 2
        out["correct"] = inspect == failed
    return out


def panel(pairs, bootstrap=None):
    groups = [row["family"] for row, _ in pairs]
    metrics, cases, comparisons = {}, {}, {}
    n = len(pairs)
    for name in (*PREDICTORS, "reuse", "inspect"):
        results = [_case(row, pred, name) for row, pred in pairs]
        cases[name] = results
        result = {k: sum(r[k] for r in results)
                  for k in ("success", "inspect", "rescue", "harm", "missed", "extra")}
        if name in PREDICTORS:
            result.update(brier=fmean(r["brier"] for r in results),
                          correct=sum(r["correct"] for r in results))
        metrics[name] = result
    if bootstrap:
        for base in PREDICTORS:
            if base == "video":
                continue
            matched = list(zip(cases["video"], cases[base]))
            changes = sum(a["action"] != b["action"] for a, b in matched)
            contrasts = {k: paired_interval(groups, [a[k] - b[k] for a, b in matched], bootstrap)
                         for k in ("brier", "success")}
            comparisons["video-" + base] = dict(
                **contrasts, changed=changes, unchanged=n - changes,
                wins=sum(a["success"] and not b["success"] for a, b in matched),
                losses=sum(not a["success"] and b["success"] for a, b in matched))
    return dict(n=n, layouts=len(set(groups)), methods=metrics, contrasts=comparisons)


def _summarize(root):
    from .audit import audit

    sets, freeze, decisions, measured = audit(root)
    spec = protocol(root)
    pairs = list(zip(measured["rows"], decisions["rows"], strict=True))
    all_cases = panel(pairs, spec["bootstrap"])
    novel = [pair for pair in pairs if pair[0]["force_N"] not in DEVELOPMENT]
    familiar = [pair for pair in pairs if pair[0]["force_N"] in DEVELOPMENT]
    forces = {str(force): panel([p for p in pairs if p[0]["force_N"] == force]) for force in HELD_OUT}
    splits = {m["split"]: dict(cases=len(m["rows"]), families=len({r["family"] for r in m["rows"]}),
              versions=m["versions"], capture_s=m["seconds"]) for m in sets}
    warm = freeze["runtime"]["latency"]["warm_ms"]
    runtime = dict(gpu=freeze["runtime"]["gpu"], parameters=freeze["runtime"]["parameters"],
                   median_ms=percentile(warm, 50), p95_ms=percentile(warm, 95),
                   warm_n=len(warm), over_480_ms=sum(t > 480 for t in warm),
                   fit_s=freeze["seconds"], predict_s=decisions["seconds"], replay_s=measured["seconds"],
                   peak_reserved_mib=max(x["runtime"]["peak_reserved_mib"] for x in (freeze, decisions)),
                   peak_allocated_mib=max(x["runtime"]["peak_allocated_mib"] for x in (freeze, decisions)),
                   versions=freeze["runtime"]["versions"])
    evidence = {k: digest(o) for k, o in (("protocol", spec), ("freeze", freeze),
                ("predictions", decisions), ("outcomes", measured))}
    return dict(schema=1, author="ZZH", name="V-JEPA 2.1 / Panda", simulation_only=True,
                protocol=spec, evidence=evidence, splits=splits, runtime=runtime,
                pairs=sum(s["cases"] for s in splits.values()), selection=freeze["selection"],
                primary=all_cases["contrasts"]["video-pixels"]["brier"],
                all=all_cases, novel=panel(novel, spec["bootstrap"]), familiar=panel(familiar),
                by_force=forces)


def report(root, verify=False):
    from .card import card

    summary = _summarize(root)
    table = card(summary)
    for name, data in (("summary.json", summary), ("card.json", table)):
        if verify:
            check(read(root / name) == data, f"Changed {name}")
        else:
            write(root / name, data)
    return dict(verified=verify, test=summary["all"]["n"], primary=summary["primary"],
                summary_sha256=file_hash(root / "summary.json"), card_sha256=file_hash(root / "card.json"))
