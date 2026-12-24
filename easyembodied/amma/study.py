"""Shared registration, disjoint layouts and paired reporting. Author ZZH."""
from __future__ import annotations

from collections import Counter
from importlib.metadata import version
import json
from math import isfinite
from pathlib import Path
import platform
from random import Random
from statistics import fmean

from ..config import EXAMPLES, read_config, require
from ..intervention import load_model, metrics, utility
from ..intervention.evaluation import grouped_interval, timings
from ..intervention.model import verify_fit
from ..intervention.study import COST, ORIGIN, file_hash, label, write
from ..records import digest, encode, local_sources
from .routing import PAIRS, model_ids

PLAN = EXAMPLES / "amma.json"
SPLITS = ("calibration", "evaluation")
CODES = ("easyembodied/amma/study.py", "easyembodied/amma/opportunity.py",
         "easyembodied/amma/routing.py", "easyembodied/intervention/model.py",
         "easyembodied/intervention/evaluation.py", "easyembodied/intervention/study.py",
         "panda_lab/data/flash.json", "playground/plans.py")
EXTRA = {"cpu": ("easyembodied/amma/cpu.py",), "rua": (
    "easyembodied/amma/advisor.py", "easyembodied/rua_local.py", "playground/cup_infer.py",
    "easyembodied/amma/ballot.py")}


def validate(plan, original):
    numeric = ("decision_ms", "call_price", "second_price", "bin_mm", "prior")
    require(set(plan) == {*SPLITS, *numeric, "forces_n", "unseen_n", "shuffle_seed", "query_quota",
                          "bootstrap", "rua"}, "Unexpected scheduling plan")
    rua = plan["rua"]
    require(isinstance(rua, dict) and set(rua) == {*SPLITS, "forces_n", "lead_ticks", "call_price"}
            and type(rua["lead_ticks"]) is int and 1 <= rua["lead_ticks"] <= 18, "Invalid RUA settings")
    require(all(type(x) in (int, float) and isfinite(x) and x > 0
                for x in [*(plan[k] for k in numeric), rua["call_price"]])
            and plan["second_price"] == COST["second"], "Invalid utility settings")
    require(type(plan["shuffle_seed"]) is int and type(plan["bootstrap"]) is int
            and 100 <= plan["bootstrap"] <= 100000 and plan["query_quota"] == .25, "Invalid study budget")
    used = set(range(0, 1116)) | set(range(3200, 3368))
    for key in ("train", "validation", "test"):
        used.update(range(*original[key]))
    for cfg in (plan, rua):
        for key in SPLITS:
            bounds = cfg[key]
            require(type(bounds) is list and len(bounds) == 2 and all(type(x) is int for x in bounds)
                    and 0 <= bounds[0] < bounds[1] <= 100000, "Invalid group range")
            ids = set(range(*bounds))
            require(not used.intersection(ids), "Reused a calibration, evaluation or development layout")
            used.update(ids)
    for x in (plan["forces_n"], plan["unseen_n"], rua["forces_n"]):
        require(type(x) is list and 1 <= len(x) <= 32 and all(
            type(v) in (float, int) and isfinite(v) and 0 <= v <= 1.5 for v in x)
                and len(set(x)) == len(x), "Invalid tray pulses")
    require(not set(plan["unseen_n"]).intersection(plan["forces_n"] + original["forces"] + original["novel"])
            and 0 in plan["forces_n"] and 0 in rua["forces_n"], "Expected new pulses and a control")
    require(all(len(cases(plan, s, "cpu")) % 4 == 0 for s in SPLITS), "Incomplete quota block")


def cases(plan, split, kind):
    cfg = plan["rua"] if kind == "rua" else plan
    forces = cfg["forces_n"] + (plan["unseen_n"] if split == "evaluation" and kind == "cpu" else [])
    result = [(seed, x) for seed in range(*cfg[split]) for x in forces]
    Random(plan["shuffle_seed"] + SPLITS.index(split)).shuffle(result)
    return result


def parents(fit):
    return {name: load_model(fit / (name + ".json")) for name in (*PAIRS, *PAIRS.values())}


def configure():
    from panda_lab import experiment
    from playground.predict import model, limits
    experiment.configure()
    model("home")
    limits()


def register(out, fit, config, workers, kind):
    from panda_lab import assets
    assets.verify(assets.directory())
    require(type(workers) is int and 1 <= workers <= 64, "Choose 1 to 64 CPU workers")
    require(fit.name == "fit", "Expected the fit subdirectory of a verified Panda run")
    verify_fit(fit.parent)
    original = read_config(fit.parent / "manifest.json")["plan"]
    plan = read_config(config)
    validate(plan, original)
    meta = dict(schema=1, author="ZZH", method="AMMA", kind=kind, plan=plan, utility=COST,
                models=model_ids(parents(fit)), parent=file_hash(fit / "freeze.json"), original=original,
                workers=workers, python=platform.python_version(), numpy=version("numpy"), mujoco=version("mujoco"),
                planning="recorded Flash · protect_progress", source=local_sources(*ORIGIN, *CODES, *EXTRA[kind]),
                resampling=dict(unit="family", seed=773, repeats=plan["bootstrap"]))
    out.mkdir(parents=True, exist_ok=False)
    write(out / "manifest.json", meta)
    return meta


def store(out, split, batches):
    path = out / (split + ".jsonl")
    result = []
    with path.open("x", encoding="utf-8") as f:
        for batch in batches:
            for r in batch:
                f.write(encode(r) + "\n")
                result.append(r)
            f.flush()
            if len(result) % 32 == 0:
                print(split, len(result), flush=True)
    return result, file_hash(path)


def read_rows(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines()]


def check_panel(data, meta):
    seen = set()
    for split in SPLITS:
        if split not in data:
            continue
        rows = data[split]
        ordered = cases(meta["plan"], split, meta["kind"])
        require(ordered == [(r["reset_seed"], r["force_n"]) for r in rows], "Invalid case order")
        reset = {}
        for r in rows:
            require(r["family"] == reset.setdefault(r["reset_seed"], r["family"]), "Changed family")
            require(r["tick"] == 72 and r["observation_sha256"] == digest(r["observation"])
                    and r["observation"]["ratio"] is None and r["observation"]["prompt_peak"] is None,
                    "Noncausal or altered observation")
            paths = r["outcomes"]
            require(set(paths) == {"inspect", "reuse"} and r["label"] == label(paths)
                    and all(v["start"] == r["start"] and v["utility"] == utility(v, k)
                            for k, v in paths.items()), "Unpaired branch")
        groups = set(reset.values())
        require(len(groups) == len(reset) and not groups & seen, "Repeated physical family")
        seen.update(groups)


def report(rows, names, contrasts, repeats):
    """All costs include unsuccessful or retired calls. Resample paired layout means."""
    totals, actions, values = {}, {}, {}
    for name in names:
        ds = [r["decisions"][name] for r in rows]
        actions[name] = [d["action"] for d in ds]
        fees = [d["charged"] for d in ds]
        stat = totals[name] = metrics(rows, actions[name], fees=fees)
        values[name] = [r["outcomes"][d["action"]]["utility"] - d["charged"]
                        for r, d in zip(rows, ds, strict=True)]
        stat.update(calls=sum(d["queried"] for d in ds), late=sum(d["late"] for d in ds),
                    reasons=dict(Counter(d["reason"] for d in ds)), sources=dict(Counter(d["source"] for d in ds)),
                    latency=timings([d["ms"] for d in ds]))
        extra = [d["additional_ms"] for d in ds if d.get("additional_ms") is not None]
        stat["extra"] = timings(extra) if extra else None
    paired = {}
    for key, ref in contrasts:
        diff = [x - y for x, y in zip(values[key], values[ref], strict=True)]
        changed, wins, losses = [], [], []
        for r, a, b in zip(rows, actions[key], actions[ref], strict=True):
            if a != b:
                changed.append(r["id"])
                ok = r["outcomes"][a]["ok"]
                if ok != r["outcomes"][b]["ok"]:
                    (wins if ok else losses).append(r["id"])
        paired[key + "-" + ref] = dict(gain=fmean(diff), ci95=grouped_interval(rows, diff, repeats),
                                      changed=changed, wins=wins, losses=losses)
    return dict(methods=totals, contrasts=paired)


def finalize(out, summary, extra=()):
    write(out / "summary.json", summary)
    files = ("manifest.json", "calibration.jsonl", "gate.json", "evaluation.jsonl", "summary.json", *extra)
    write(out / "hashes.json", {k: file_hash(out / k) for k in files})
