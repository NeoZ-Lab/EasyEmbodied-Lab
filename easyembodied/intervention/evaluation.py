"""Score frozen choices only after both physical outcomes have been collected."""
from collections import Counter, defaultdict
from math import isfinite
from random import Random
from statistics import fmean

from ..config import require
from ..records import digest, local_sources
from .integrity import load_data
from .model import frozen_policy, verify_fit
from .study import ACTIONS, COST, SPLITS, VIEWS, charged, file_hash, manifest, read, utility, write


def percentile(values, p):
    values = sorted(values)
    k = (len(values) - 1) * p
    i = int(k)
    return values[i] + (k - i) * (values[min(i + 1, len(values) - 1)] - values[i])


def timings(samples):
    return dict(n=len(samples), median_ms=percentile(samples, .5), p95_ms=percentile(samples, .95),
                max_ms=max(samples), over_40ms=sum(t > 40 for t in samples))


def metrics(rows, actions, *, fees=None):
    """One action and optional non-negative utility fee per case. Families must be balanced."""
    require(len(rows) > 0 and len(rows) == len(actions), "Missing trials or decisions")
    if fees is None:
        fees = [0.] * len(rows)
    require(len(fees) == len(rows) and all(isfinite(x) and x >= 0 for x in fees), "Invalid fees")
    require(all(a in ACTIONS for a in actions), "Invalid branch")
    require(len({row["id"] for row in rows}) == len(rows), "Repeated case")
    families = Counter(r["family"] for r in rows)
    require(len(set(families.values())) == 1, "Choose equal-sized layout groups")
    baseline = [r["outcomes"]["reuse"] for r in rows]
    selected = [r["outcomes"][a] for r, a in zip(rows, actions)]
    wins = sum(not a["ok"] and b["ok"] for a, b in zip(baseline, selected))
    losses = sum(a["ok"] and not b["ok"] for a, b in zip(baseline, selected))
    possible = sum(not r["ok"] for r in baseline)
    among_ok = sum(a == "inspect" and b["ok"] for a, b in zip(actions, baseline))
    paired = [a["seconds"] - b["seconds"] for a, b in zip(baseline, selected) if a["ok"] and b["ok"]]
    unnecessary = sum(a == "inspect" and row["label"]["delta"] <= 0 for a, row in zip(actions, rows))
    gain = [utility(path, a) - fee for path, a, fee in zip(selected, actions, fees)]
    true_max = fmean(max(utility(r["outcomes"][a], a) for a in ACTIONS) for r in rows)
    success = sum(p["ok"] for p in selected)
    n = len(rows)
    return dict(n=n, families=len(families), successes=success, success_rate=success / n,
                inspections=actions.count("inspect"), rescues=wins, harms=losses,
                recovery_rate=wins / possible if possible else None,
                checks_on_success=among_ok, baseline_successes=n - possible,
                check_rate_on_success=among_ok / (n - possible) if possible < n else None,
                nonpositive_checks=unnecessary,
                realigns=sum(p["realigns"] for p in selected), violations=sum(p["violations"] for p in selected),
                charged_s=fmean(charged(p) for p in selected),
                successful_s=fmean(p["seconds"] for p in selected if p["ok"]) if success else None,
                paired_success_saved_s=fmean(paired) if paired else None, paired_successes=len(paired),
                mean_u=fmean(gain), mean_fee=fmean(fees), oracle_regret=true_max - fmean(gain))


def grouped_interval(rows, values, repeats, seed=773):
    """A paired percentile interval. Resample full layout means, never individual forces."""
    groups = defaultdict(list)
    for r, value in zip(rows, values, strict=True):
        groups[r["family"]].append(value)
    means = [fmean(g) for g in groups.values()]
    rng = Random(seed)
    samples = [fmean(rng.choices(means, k=len(means))) for _ in range(repeats)]
    return [percentile(samples, .025), percentile(samples, .975)]


def _verify_predictions(root, rows):
    frozen = frozen_policy(root / "fit")
    for row in rows:
        original = row["frozen"]
        replay = frozen(row["observation"])
        require(set(original) == set(replay), "Predictor inventory changed")
        for key, data in replay.items():
            before = dict(original[key])
            if "ms" in data:
                require(before.pop("ms") >= 0, "Invalid inference clock")
                data.pop("ms")
            require(data == before, "Recomputed decision mismatch")


def _score(rows, spec):
    repeats = spec["plan"]["bootstrap"]
    primary = spec["primary"]
    methods = {}
    names = rows[0]["frozen"]
    choices = {k: [r["frozen"][k]["action"] for r in rows] for k in names}
    values = {k: [utility(r["outcomes"][a], a) for r, a in zip(rows, actions)]
              for k, actions in choices.items()}
    for name, actions in choices.items():
        result = methods[name] = metrics(rows, actions)
        result["mean_u_95"] = grouped_interval(rows, values[name], repeats)
        if "delta" in names[name]:
            outputs = [r["frozen"][name] for r in rows]
            def errors(field):
                return [o[field] - r["label"][field] for o, r in zip(outputs, rows)]

            result.update(delta_mae=fmean(map(abs, errors("delta"))),
                          rescue_brier=fmean(x**2 for x in errors("rescue")),
                          harm_brier=fmean(x**2 for x in errors("harm")),
                          seconds_mae=fmean(map(abs, errors("seconds"))),
                          value_ms=timings([p["ms"] for p in outputs]))
        if "-" not in name:
            print(name, result["successes"], result["inspections"], round(result["mean_u"], 6))
    contrasts = {}
    for new, base in ([(primary, k) for k in ("visual", "threshold", "cut_depth", "cut_jepa",
                                            "surface", "pair", "inspect", "reuse")]
                      + [("pair", "depth"), ("jepa", "threshold"), ("surface", "depth")]):
        diff = [a - b for a, b in zip(values[new], values[base])]
        contrasts[new + "-" + base] = dict(gain=fmean(diff), ci95=grouped_interval(rows, diff, repeats),
                                          changed=sum(a != b for a, b in zip(choices[new], choices[base])))
    return dict(methods=methods, contrasts=contrasts)


def report(root):
    spec, locks = manifest(root), verify_fit(root)
    data = load_data(root, SPLITS)
    rows = data["test"]
    _verify_predictions(root, rows)
    out = dict(author="ZZH", manifest=digest(spec), frozen=file_hash(root / "fit/freeze.json"),
               test=file_hash(root / "test.jsonl"), choices=locks["choices"], cuts=locks["cuts"],
               bootstrap=dict(repeats=spec["plan"]["bootstrap"], seed=773, unit="family"),
               monitor=timings([v for r in rows for v in r["monitor_ms"]]),
               monitor_per_case=timings([sum(r["monitor_ms"]) for r in rows]),
               check={k: timings([r["outcomes"][k]["check_ms"] for r in rows]) for k in ACTIONS},
               source=local_sources("easyembodied/intervention/evaluation.py"))
    for panel in ("common", "novel"):
        print(panel, "method successes inspections utility")
        out[panel] = _score([r for r in rows if r["panel"] == panel], spec)
    write(root / "summary.json", out)
    return out
