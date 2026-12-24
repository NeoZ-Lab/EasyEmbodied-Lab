"""Use a frozen planner table on a fresh sensor reading. Never call a network service."""
from __future__ import annotations

from math import isfinite
import re
from time import perf_counter_ns

from ..amma.plans import N, TOOLS, partition
from ..amma.routing import PAIRS, model_ids
from ..amma.transfer import pick, result
from ..config import read_config, require
from ..intervention import predict
from ..records import digest


def load(path, gate, models):
    spec = read_config(path)
    sha = spec.pop("sha256", None)
    require(gate and digest(spec) == sha and spec["parent"] == gate["sha256"]
            and spec["models"] == model_ids(models) and spec["query_fee"] == gate["fee"],
            "Planner or parent policy changed")
    tables = spec["tables"]
    names = set(tables["depth"])
    require(set(tables) == set(PAIRS) and names == set(tables["surface"])
            and spec["winner"] in names and 1 < len(names) <= 7
            and isfinite(spec["threshold"]) and spec["threshold"] > 0,
            "Unexpected planner inventory")
    routes = {}
    for base in PAIRS:
        for name in sorted(names):
            entry = tables[base][name]
            require(re.fullmatch(r"[A-Za-z0-9_.-]{1,96}", name) and type(entry["valid"]) is bool
                    and type(entry["table"]) is list and len(entry["table"]) == N
                    and all(option in TOOLS for option in entry["table"])
                    and isfinite(entry["prep"]) and entry["prep"] >= 0, "Invalid planner table")
            if entry["valid"]:
                routes[f"plan/{base}/{name}"] = (base, name)
    require(all(f'plan/{base}/{spec["winner"]}' in routes for base in PAIRS), "Invalid selected plan")
    return dict(spec, sha256=sha), routes


def route(spec, models, cue, base, name):
    """Single decision with an unused quota. Report preparation separately from the live cost."""
    start = perf_counter_ns()
    obs = cue.observed
    cheap = predict(models[base], obs)
    slot = partition(cheap["delta"], obs.displacement_mm)
    choice, prep = pick(spec, base, name, slot, False)
    candidate = ratio = query_ms = None
    signals = []
    if choice != "L":
        full, signals, query_ms = cue.query()
        ratio = full.ratio
        candidate = (predict(models[PAIRS[base]], full) if choice == "J" else
                     dict(action="inspect" if ratio > spec["threshold"] else "reuse"))
    elapsed = (perf_counter_ns() - start) / 1e6
    data = result(spec, base, cheap, choice, candidate, ratio, slot, 0., 1, elapsed)
    data.update(output=candidate if choice != "L" and not data["late"] else cheap,
                planner=name, stored_plan_sha256=spec["sha256"], base=base, signals=signals,
                query_ms=query_ms, preparation_u=prep, single_decision=True)
    return data
