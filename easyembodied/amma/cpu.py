"""Buy a residual window only when the estimated improvement pays for it. Author ZZH."""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from random import Random
from statistics import fmean

from ..config import require
from ..intervention.study import write
from .opportunity import fork
from .routing import BUDGETED, PAIRS, POLICIES, decide, fit_gate, load_gate, route, uncalibrated
from .study import cases, check_panel, configure, finalize, parents, register, report, store


def _init(fit):
    global _models
    configure()
    _models = parents(fit)


def _block(job):
    panel, gate, actions, order_seed = job
    names = [(base, policy) for base in PAIRS for policy in actions]
    quotas = set()
    rng = Random(order_seed)

    def select(cue):
        rng.shuffle(names)
        ds = {}
        for base, policy in names:
            name = base + "_" + policy
            d = route(_models, gate, base, cue, policy, allowed=name not in quotas)
            if d["queried"] and policy in BUDGETED:
                quotas.add(name)
            ds[name] = d
        return ds

    rows = []
    for seed, force in panel:
        row = fork(seed, force, select)
        # Store the common trace once. No method can read another method's residuals.
        for d in row["decisions"].values():
            trace = d.pop("signals")
            if d["queried"]:
                require(trace == row.setdefault("signals", trace), "Different State-JEPA results")
        rows.append(row)
    return rows


def _measure(pool, out, meta, split, gate):
    plan = meta["plan"]
    grid = cases(plan, split, "cpu")
    methods = POLICIES if split == "evaluation" else ("always",)
    jobs = [(grid[i:i+4], gate, methods, plan["shuffle_seed"]+i) for i in range(0, len(grid), 4)]
    return store(out, split, pool.map(_block, jobs))


def order_sensitivity(rows, gate):
    """Replay existing branches under alternative orders. No extra independent trials."""
    runs = {}
    for base in PAIRS:
        decisions = [r["decisions"][base + "_always"] for r in rows]
        delta = [r["outcomes"][d["action"]]["utility"] -
                 r["outcomes"][d["cheap"]["action"]]["utility"] - gate["fee"]
                 for r, d in zip(rows, decisions, strict=True)]
        for policy in BUDGETED:
            wants = [decide(gate, base, policy, True, d["cheap"]["delta"],
                            r["observation"]["displacement_mm"])[0]
                     for r, d in zip(rows, decisions, strict=True)]
            counts, advantages = [], []
            for seed in range(10000, 10128):
                order = list(range(len(rows)))
                Random(seed).shuffle(order)
                used = [next((i for i in order[j:j+4] if wants[i]), None)
                        for j in range(0, len(rows), 4)]
                gains = [delta[i] for i in used if i is not None]
                counts.append(len(gains))
                advantages.append(sum(gains) / len(rows))
            runs[base + "_" + policy] = dict(orders=len(counts), calls=[min(counts), max(counts)],
                                             mean_gain=fmean(advantages),
                                             gain_range=[min(advantages), max(advantages)])
    return runs


def results(rows, plan, gate):
    names = [base + "_" + policy for base in PAIRS for policy in POLICIES]
    contrasts = [(b + "_adaptive", b + "_" + p) for b in PAIRS for p in POLICIES if p != "adaptive"]
    contrasts += [(b + "_always", b + "_never") for b in PAIRS]
    subsets = {"all": rows, "common": [r for r in rows if r["force_n"] in plan["forces_n"]],
               "novel": [r for r in rows if r["force_n"] in plan["unseen_n"]]}
    summary = {k: report(group, names, contrasts, plan["bootstrap"]) for k, group in subsets.items()}
    summary["order_replay"] = order_sensitivity(rows, gate)
    return summary


def run(args):
    fit, out = args.fit, args.out
    meta = register(out, fit, args.config, args.workers, "cpu")
    plan, models = meta["plan"], parents(fit)
    with ProcessPoolExecutor(args.workers, mp_context=get_context("spawn"),
                             initializer=_init, initargs=(fit,)) as pool:
        train, sha = _measure(pool, out, meta, "calibration", uncalibrated(plan, models))
        check_panel(dict(calibration=train), meta)
        write(out / "gate.json", fit_gate(plan, models, train, sha))
        frozen = load_gate(out / "gate.json", models)
        test, _ = _measure(pool, out, meta, "evaluation", frozen)
    check_panel(dict(calibration=train, evaluation=test), meta)
    summary = results(test, plan, frozen)
    finalize(out, summary)
    for name, result in summary["all"]["methods"].items():
        print(name, "calls", result["calls"], "success", result["successes"],
              "inspections", result["inspections"], "net utility", round(result["mean_u"], 6))
