"""Optional value-of-information scheduler for a single Panda decision. Author ZZH."""
from __future__ import annotations

from collections import defaultdict
from math import floor, fsum, isfinite
from statistics import median
from time import perf_counter_ns

from ..config import read_config, require
from ..intervention import predict
from ..intervention.evaluation import percentile
from ..records import digest

PAIRS = {"surface": "joint", "depth": "pair"}
BUDGETED = ("fixed", "margin", "adaptive")
POLICIES = ("never", "always", *BUDGETED)


def model_ids(models):
    return {name: models[name]["sha256"] for name in (*PAIRS, *PAIRS.values())}


def bucket(mm, width):
    require(type(mm) in (int, float) and isfinite(mm) and mm >= 0, "Invalid observed displacement")
    return str(floor(mm / width))


def bins(samples, width, prior):
    """A fixed shrinkage prior. Empty buckets predict zero incremental utility."""
    groups = defaultdict(list)
    for mm, value in samples:
        require(isfinite(value), "Invalid calibration gain")
        groups[bucket(mm, width)].append(value)
    return {k: dict(n=len(v), gain=fsum(v) / (len(v) + prior)) for k, v in groups.items()}


def expected(table, mm, width):
    return table.get(bucket(mm, width), {}).get("gain", 0.0)


def tariff(plan, ms):
    return plan["call_price"] + ms * plan["second_price"] / 1000


def uncalibrated(plan, models):
    return dict(schema=1, models=model_ids(models), decision_ms=plan["decision_ms"],
                bin_mm=plan["bin_mm"], fee=0.0, routes={k: dict(bins={}, margin=0.) for k in PAIRS})


def seal(contents):
    return dict(contents, sha256=digest(contents))


def fit_gate(plan, models, rows, calibration_sha):
    """Read only the calibration panel, after each paired fork and decision has closed."""
    gate = uncalibrated(plan, models)
    ms = []
    for base in PAIRS:
        samples, margins = [], []
        for row in rows:
            d = row["decisions"][base + "_always"]
            require(d["queried"], "Incomplete calibration")
            out = row["outcomes"]
            change = out[d["action"]]["utility"] - out[d["cheap"]["action"]]["utility"]
            samples.append((row["observation"]["displacement_mm"], change))
            margins.append(abs(d["cheap"]["delta"]))
            ms.append(d["additional_ms"])
        gate["routes"][base] = dict(bins=bins(samples, gate["bin_mm"], plan["prior"]),
                                    margin=percentile(margins, plan["query_quota"]))
    gate.update(calibration=calibration_sha, median_ms=median(ms), fee=tariff(plan, median(ms)),
                plan_sha256=digest(plan))
    return seal(gate)


def load_gate(path, models):
    gate = read_config(str(path))
    sha = gate.pop("sha256", None)
    require(digest(gate) == sha and gate.get("schema") == 1
            and gate["models"] == model_ids(models), "Gate or parent policy changed")
    require(gate["bin_mm"] > 0 and gate["fee"] >= 0 and gate["decision_ms"] > 0
            and set(gate["routes"]) == set(PAIRS), "Invalid scheduling parameters")
    return dict(gate, sha256=sha)


def decide(gate, base, policy, allowed, delta, mm):
    """No trial identity, simulation handle, force, forecast or outcome enters this test."""
    require(base in PAIRS and policy in POLICIES and type(allowed) is bool, "Invalid route")
    spec = gate["routes"][base]
    gain = expected(spec["bins"], mm, gate["bin_mm"])
    wants = {"always": True, "never": False, "fixed": True,
             "margin": abs(delta) <= spec["margin"], "adaptive": gain > gate["fee"]}[policy]
    query = wants and (policy not in BUDGETED or allowed)
    reason = "quota" if wants and not query else "pay" if query else "save"
    return query, gain, reason


def route(models, gate, base, cue, policy, allowed=True):
    """Compute the cheap action first and retire late advice, including late agreeing votes."""
    start = perf_counter_ns()
    require(base in PAIRS and cue.observed.ratio is None, "Expected a model-free observation")
    cheap = predict(models[base], cue.observed)
    query, gain, reason = decide(gate, base, policy, allowed, cheap["delta"], cue.observed.displacement_mm)
    ready = perf_counter_ns()
    candidate = ratio = query_ms = additional = None
    signals = []
    if query:
        sensed, signals, query_ms = cue.query()
        ratio = sensed.ratio
        candidate = predict(models[PAIRS[base]], sensed)
    finish = perf_counter_ns()
    elapsed = (finish - start) / 1e6
    late = elapsed > gate["decision_ms"]
    if query:
        additional = (finish - ready) / 1e6
        if late:
            reason = "expired"
    use = query and not late
    output = candidate if use else cheap
    return dict(action=output["action"], source=PAIRS[base] if use else base, output=output,
                cheap=cheap, candidate=candidate, queried=query, ratio=ratio, signals=signals,
                query_ms=query_ms, additional_ms=additional, cheap_ms=(ready-start) / 1e6,
                ms=elapsed, late=late, gain=gain, fee=gate["fee"], charged=gate["fee"] if query else 0.,
                reason=reason, gate_sha256=gate.get("sha256"))
