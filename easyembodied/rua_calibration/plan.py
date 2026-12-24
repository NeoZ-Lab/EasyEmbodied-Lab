"""Fit all scalar decision rules before sampling any new test observations."""
from __future__ import annotations

from math import fsum

from ..config import require
from ..intervention.study import COST, read, write
from ..records import digest, local_sources
from ..rua_study.report import _read, report
from ..rua_study.study import (FORCES as DEV_FORCES, SOURCES, WEIGHTS, decide, file_hash, inputs)

ARMS = ("uncapped", "surface", "blind")
FORCES = (0, 0.4, 0.55, 0.7, 1.35)
TYPES = ("strict", "normal", "reverse", "mean_05", "mean_fit", "normal_fit", "reverse_fit")
SCORES = ("mean", "normal", "reverse")
LAYOUTS = range(8200, 8224)
BASES = ("reuse", "inspect", "visual", "jepa", "visual_fit", "jepa_fit")
PRIMARY = ("uncapped_mean_fit", "uncapped_mean_05")
METHODS = (*BASES, *(a + "_" + k for a in ARMS for k in TYPES))
NATIVE = (*SOURCES, "easyembodied/rua_calibration/plan.py", "easyembodied/rua_calibration/engine.py",
          "easyembodied/rua_study/report.py", "easyembodied/rua_study/cards.py", "panda_lab/assets.py",
          "playground/plans.py", "playground/readiness.py", "playground/spec.py")


def cases():
    return [(s, f) for s in LAYOUTS for f in FORCES]


def visible(obs):
    variants = inputs(obs)
    return {k: variants[k] for k in ARMS}


def freeze(obs):
    return {k: digest(e) for k, e in visible(obs).items()}


def probabilities(pair):
    x, y = [v["scores"]["inspect"] for v in pair["runs"]]
    return dict(mean=(x + y) / 2, normal=x, reverse=y)


def features(obs, pairs):
    """The rule sees only public sensor readings and three pairs of local model ballots."""
    out = {"visual": obs["displacement_mm"], "jepa": obs["ratio"]}
    for arm in ARMS:
        out.update({arm + "_" + k: v for k, v in probabilities(pairs[arm]).items()})
    return out


def choose(value, threshold):
    return "inspect" if value > threshold else "reuse"


def actions(obs, pairs, fits):
    scores = features(obs, pairs)
    result = dict(reuse="reuse", inspect="inspect", visual=choose(scores["visual"], 8.),
                  jepa=choose(scores["jepa"], 1.))
    for arm in ARMS:
        prefix = arm + "_"
        pair = pairs[arm]
        result[prefix + "strict"] = decide(pair)["action"]
        for order in ("normal", "reverse"):
            result[prefix + order] = pair[order]
        result[prefix + "mean_05"] = choose(scores[prefix + "mean"], .5)
    for name, value in scores.items():
        result[name + "_fit"] = choose(value, fits[name]["threshold"])
    require(set(result) == set(METHODS), "Decision inventory changed")
    return result


def fit(rows, name):
    """All possible partitions of distinct development scores, including both constants."""
    xs = sorted(set(r["values"][name] for r in rows))
    thresholds = [-1., *((a + b) / 2 for a, b in zip(xs, xs[1:])), xs[-1]]
    def measure(cut):
        decisions = [choose(r["values"][name], cut) for r in rows]
        gain = fsum(r["utility"][a] for a, r in zip(decisions, rows)) / len(rows)
        return dict(threshold=cut, utility=gain, checks=decisions.count("inspect"),
                    successes=sum(r["ok"][a] for a, r in zip(decisions, rows)))
    curve = [measure(cut) for cut in thresholds]
    best = max(curve, key=lambda r: (r["utility"], -r["checks"], r["threshold"]))
    return dict(**best, candidates=len(curve), curve=curve)


def development(root):
    """The original small ablation is development material in this separate experiment."""
    report(root, verify=True)
    spec, rows, ready, votes = _read(root)
    require(spec["first"] == 8000 and spec["layouts"] == 12 and len(rows) == 36,
            "Use the original 12-layout development study")
    data = []
    for row in rows:
        pairs = {k: votes[row["frozen"][k]] for k in ARMS}
        paths = row["outcomes"]
        data.append(dict(id=row["id"], layout=row["reset_seed"], family=row["family"],
                         start=row["start"], wrist=row["wrist_sha256"], observation=row["observation_sha256"],
                         values=features(row["observation"], pairs),
                         utility={k: p["utility"] for k, p in paths.items()}, ok={k: p["ok"] for k, p in paths.items()}))
    return dict(cases=data, manifest=file_hash(root / "manifest.json"), hashes=read(root / "hashes.json"),
                model=ready["model_sha256"], files=ready["files"])


def protocol(dev):
    rows = dev["cases"]
    require(dev["model"] == WEIGHTS and len(rows) == 36 and len({r["family"] for r in rows}) == 12
            and [r["layout"] for r in rows] == [s for s in range(8000, 8012) for _ in DEV_FORCES]
            and [r["id"] for r in rows] == [f"pulse-{s}-{f}" for s in range(8000, 8012) for f in DEV_FORCES],
            "Unexpected development panel")
    fitted = {name: fit(rows, name) for name in sorted(rows[0]["values"])}
    return dict(schema=1, author="ZZH", development=digest(dev), tick=72, hz=25,
                layouts=[LAYOUTS.start, LAYOUTS.stop], forces_n=list(FORCES),
                unseen_n=[f for f in FORCES if f not in DEV_FORCES], arms=list(ARMS), methods=list(METHODS),
                model=WEIGHTS, precision="BF16", batch=False, warmup=2, utility=COST,
                primary=list(PRIMARY), primary_metric="paired mean physical utility difference before inference cost",
                secondary=["success", "rescues and losses", "immediate and later checks", "proposal order",
                           "fixed and fitted single orders", "separate force panels", "latency and peak memory"],
                bootstrap=dict(repeats=4000, seed=773, unit="layout"),
                rule="Strictly greater than cut. The mean is arithmetic on two conditional inspect scores.",
                split="Strict consensus rejects ties and splits. Fallback is reuse. Raw single ballots retain first-letter ties.",
                grid="Each gap midpoint plus -1 and the maximum. Maximize development mean U, then fewer checks, then larger cut.",
                design="Actual serial GPU inference once per distinct input. Offline paired MuJoCo replay. No deployment deadline.",
                fits=fitted, sources=local_sources(*NATIVE))


def register(root, dev_root):
    dev = development(dev_root)
    spec = protocol(dev)
    root.mkdir(parents=True, exist_ok=False)
    write(root / "development.json", dev)
    write(root / "manifest.json", spec)
    return dict(manifest=digest(spec), cases=len(cases()),
                cuts={k: v["threshold"] for k, v in spec["fits"].items()})


def manifest(root):
    spec = read(root / "manifest.json")
    require(spec == protocol(read(root / "development.json")), "Plan, development scores, fit or sources changed")
    return spec
