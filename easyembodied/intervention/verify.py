"""Read-only verification of a completed paired Panda study. Uses the standard library."""
import argparse
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from statistics import fmean

from ..config import require
from ..records import digest, encode, local_sources
from .evaluation import _score, _verify_predictions, timings
from .integrity import load_data
from .model import load_model, predict, verify_fit
from .study import ACTIONS, SPLITS, VIEWS, file_hash, manifest, read
from .train import _cut


def _validation_picks(fit, plan, data, inventory, cuts, prefix=""):
    """Independently replay validation-based selection, including tie order."""
    training = read(fit / "training.json")
    seeds = sorted(plan["fit_seeds"])
    for field in ("depth", "jepa"):
        require(cuts[field] == _cut(data["train"], field), "Threshold changed")
    for view in VIEWS:
        options = []
        for seed in seeds:
            key = f"{prefix}{view}-{seed}"
            result = training["runs"][key]
            model = load_model(fit / f"{key}.json")
            last = load_model(fit / f"{key}-last.json")
            for m in (model, last):
                require(m["seed"] == seed and m["view"] == view and m["data"] == inventory,
                        "Model assignment changed")
                u = fmean(r["outcomes"][predict(m, r["observation"])["action"]]["utility"]
                          for r in data["validation"])
                require(abs(u - m["validation_u"]) < 1e-10, "Validation score mismatch")
            best = max(result["history"], key=lambda e: e["validation_u"])
            require(model["epoch"] == best["epoch"] and model["validation_u"] == best["validation_u"]
                    and last["epoch"] == plan["epochs"] and last["validation_u"] == result["history"][-1]["validation_u"],
                    "Checkpoint selection mismatch")
            options.append(model)
        yield view, max(options, key=lambda m: m["validation_u"])


def _cross_study(first, other):
    """Check for shared resets, decision states and observations across both collections."""
    keys = "reset_seed", "family", "start", "wrist_sha256", "observation_sha256"
    held = {k: {r[k] for split in first.values() for r in split} for k in keys}
    for row in other:
        for key in keys:
            require(row[key] not in held[key], f"Cross-study overlap in {key}")


def _coverage(root, first):
    from . import coverage

    spec = coverage._spec(root)
    fit = root / "fit"
    lock = read(fit / "freeze.json")
    seen = {}
    dev = list(coverage._load(root, "dev", seen))
    rows = list(coverage._load(root, "test", seen))
    _cross_study(first, dev + rows)
    for arm in coverage.ARMS:
        data = dict(train=[r for r in dev if r["split"] == "train" and r["arm"] in ("both", arm)],
                    validation=[r for r in dev if r["split"] == "validation"])
        ids = {k: digest([r["id"] for r in v]) for k, v in data.items()}
        for view, best in _validation_picks(fit, spec["plan"], data, ids, lock["cuts"][arm], arm + "-"):
            name = f"{arm}/{view}"
            picked = f"{arm}-{view}-{best['seed']}"
            require(lock["active"][name] == picked and lock["selected"][name] ==
                    dict(checkpoint=picked, epoch=best["epoch"], validation_u=best["validation_u"]),
                    "Coverage selection changed")
    summary = read(root / "summary.json")
    require(summary["freeze"] == file_hash(fit / "freeze.json")
            and summary["test"] == file_hash(root / "test.jsonl")
            and summary["protocol"] == digest(spec), "Coverage provenance mismatch")
    for panel in ("positive", "zero", "all"):
        cases = [r for r in rows if panel == "all" or (r["force_n"] > 0) == (panel == "positive")]
        require(summary[panel] == coverage._paired(cases, spec["plan"]["bootstrap"]),
                "Recomputed coverage metrics differ")
    return dict(cases=dict(dev=len(dev), test=len(rows)), families=len({r["family"] for r in dev + rows}),
                choices=sum(len(r["frozen"]) for r in rows), summary_sha256=file_hash(root / "summary.json"))


def verify(root, coverage=None):
    spec = manifest(root)
    lock = verify_fit(root)
    require(local_sources(*lock["sources"]) == lock["sources"], "Fit implementation changed")
    data = load_data(root, SPLITS)
    fit = root / "fit"
    for view, best in _validation_picks(fit, spec["plan"], data, lock["data"], lock["cuts"]):
        require(lock["choices"][view] == dict(seed=best["seed"], epoch=best["epoch"])
                and load_model(fit / f"{view}.json") == best, "Seed selection mismatch")
    rows = data["test"]
    _verify_predictions(root, rows)
    summary = read(root / "summary.json")
    require(summary["manifest"] == digest(spec) and summary["frozen"] == file_hash(fit / "freeze.json")
            and summary["test"] == file_hash(root / "test.jsonl")
            and summary["source"] == local_sources("easyembodied/intervention/evaluation.py")
            and summary["choices"] == lock["choices"] and summary["cuts"] == lock["cuts"]
            and summary["bootstrap"] == dict(repeats=spec["plan"]["bootstrap"], seed=773, unit="family"),
            "Report provenance mismatch")
    require(summary["monitor"] == timings([v for r in rows for v in r["monitor_ms"]])
            and summary["monitor_per_case"] == timings([sum(r["monitor_ms"]) for r in rows])
            and summary["check"] == {k: timings([r["outcomes"][k]["check_ms"] for r in rows]) for k in ACTIONS},
            "Timing mismatch")
    with redirect_stdout(StringIO()):
        for panel in ("common", "novel"):
            expect = _score([r for r in rows if r["panel"] == panel], spec)
            require(summary[panel] == expect, "Recomputed metrics differ")
    result = dict(cases={k: len(rows) for k, rows in data.items()}, models=len(lock["models"]),
                families=len({r["family"] for split in data.values() for r in split}),
                choices=sum(len(r["frozen"]) for r in rows), summary_sha256=file_hash(root / "summary.json"))
    if coverage:
        result["coverage"] = _coverage(coverage, data)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--coverage", type=Path, help="Also verify the separate force coverage experiment")
    args = parser.parse_args()
    print(encode(verify(args.root, args.coverage)))
