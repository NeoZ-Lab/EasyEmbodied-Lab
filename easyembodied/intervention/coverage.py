"""Does varying tray force during training change transfer? A new paired study."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from multiprocessing import get_context
import os
from pathlib import Path
from random import Random

from ..config import require
from ..records import digest, encode, local_sources
from .collect import trial
from .evaluation import grouped_interval, metrics
from .integrity import validate
from .model import baseline, load_model, predict, thresholds
from .study import PLAN, VIEWS, file_hash, protocol, read, row_key, utility, write

ARMS = ("grid", "varied")
BOUNDS = dict(train=[3200, 3272], validation=[3272, 3296], test=[3296, 3368])


def protocol2():
    """Assign every positive random draw a unique six-decimal force before simulation."""
    config = dict(read(PLAN), **BOUNDS)
    spec = protocol(config)
    rng = Random(90771)
    taken = set(config["forces"] + config["novel"] + [0.1, 0.5, 0.75, 0.95])
    schedule = []
    for split, limits in BOUNDS.items():
        for seed in range(*limits):
            schedule.append([seed, 0, split, "both"])
            if split == "train":
                for force in config["forces"]:
                    if force:
                        schedule.append([seed, force, split, "grid"])
            for band in range(8):
                while True:
                    force = (band * 187500 + rng.randrange(1, 187500)) / 1e6
                    if force not in taken:
                        break
                taken.add(force)
                schedule.append([seed, force, split, "varied" if split == "train" else "both"])
    # Only schedule drives this study. Inherited grid values are a training control
    # and exclusions from sampling. No grid value is reused in the positive-force test.
    spec.update(schedule=schedule, rng=90771, reference="grid/joint", primary="varied/joint",
                estimand="mean utility on positive six-decimal draws, bootstrap by physical family",
                secondary=["no force", "all", "surface", "JEPA and depth ablations"],
                train_only_cut=["depth", "jepa"], source=local_sources(
                    "easyembodied/intervention/collect.py", "easyembodied/intervention/integrity.py",
                    "easyembodied/intervention/model.py", "easyembodied/intervention/train.py"))
    return spec


def _spec(root):
    spec = read(root / "manifest.json")
    require(spec == protocol2(), "Mismatched coverage registration")
    return spec


def _schedule(spec, stage):
    return [item for item in spec["schedule"] if (item[2] == "test") == (stage == "test")]


def _loader(root):
    fit = root / "fit"
    freeze = read(fit / "freeze.json")
    require(freeze["protocol"] == digest(_spec(root))
            and freeze["source"] == file_hash(Path(__file__))
            and freeze["development"] == file_hash(root / "dev.jsonl"),
            "Model source changed")
    models = {name: load_model(fit / f"{key}.json") for name, key in freeze["active"].items()}
    require({name: model["sha256"] for name, model in models.items()} == freeze["hashes"],
            "Coverage model changed")

    def choose(obs):
        results = {k: dict(action=a) for k, a in baseline(obs).items()}
        for arm, cuts in freeze["cuts"].items():
            results.update({f"{arm}/{k}": dict(action=a) for k, a in thresholds(obs, cuts).items()})
        results.update({name: predict(mdl, obs) for name, mdl in models.items()})
        return results

    return choose


_choose = None


def _setup(root):
    from panda_lab import experiment
    experiment.configure()
    if root:
        global _choose
        _choose = _loader(root)


def _collect(item):
    seed, force, split, arm = item
    return dict(trial(seed, force, _choose), split=split, arm=arm)


def collect(root, stage, workers):
    from panda_lab import assets

    require(stage in ("dev", "test") and workers > 0, "Invalid stage")
    assets.verify(assets.directory())
    if stage == "dev":
        root.mkdir(parents=True, exist_ok=False)
        write(root / "manifest.json", protocol2())
    else:
        _loader(root)
    spec = _spec(root)
    todo = _schedule(spec, stage)
    path = root / f"{stage}.jsonl"
    ticket = dict(spec=digest(spec), n=len(todo),
                  frozen=file_hash(root / "fit/freeze.json") if stage == "test" else None)
    write(root / f"{stage}-start.json", ticket)
    with path.open("x", encoding="utf-8") as f, ProcessPoolExecutor(
            max_workers=workers, mp_context=get_context("spawn"), initializer=_setup,
            initargs=(root if stage == "test" else None,)) as pool:
        for i, row in enumerate(pool.map(_collect, todo), 1):
            f.write(encode(row) + "\n")
            if i % 50 == 0 or i == len(todo):
                f.flush()
                print(stage, i, len(todo), flush=True)
    write(root / f"{stage}.json", dict(ticket, sha256=file_hash(path)))


def _load(root, stage, seen):
    spec = _spec(root)
    path = root / f"{stage}.jsonl"
    meta = read(root / f"{stage}.json")
    require(meta["spec"] == digest(spec) and meta["sha256"] == file_hash(path),
            "Coverage data changed")
    if stage == "test":
        require(meta["frozen"] == file_hash(root / "fit/freeze.json"), "Changed test checkpoint")
        predict_all = _loader(root)
    with path.open(encoding="utf-8") as stream:
        for line, item in zip(stream, _schedule(spec, stage), strict=True):
            seed, force, split, arm = item
            row = json.loads(line)
            validate(row)
            require(row["id"] == row_key(seed, force) and row["reset_seed"] == seed
                    and row["force_n"] == force and row["split"] == split and row["arm"] == arm,
                    "Assignment changed")
            require(seen.setdefault(seed, row["family"]) == row["family"], "Reset changed")
            for key in ("family", "start", "wrist_sha256", "observation_sha256"):
                require(seen.setdefault((key, row[key]), seed) == seed, "Duplicate across physical families")
            if stage == "test":
                require(row["frozen"] == predict_all(row["observation"]), "Decision mismatch")
            yield row


def fit(root, device):
    """Use exactly the same model and seed loop for both curricula."""
    from .train import _cut, _run

    os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
    import torch
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    if device == "cuda":
        require(torch.cuda.device_count() == 1, "Choose one CUDA device")
        torch.backends.cuda.matmul.allow_tf32 = False
    spec = _spec(root)
    plan = spec["plan"]
    development = list(_load(root, "dev", {}))
    shared = [row for row in development if row["split"] == "validation"]
    target = root / "fit"
    target.mkdir()
    checkpoints, active, hashes, limits, selected = {}, {}, {}, {}, {}
    for arm in ARMS:
        training = [r for r in development if r["split"] == "train" and r["arm"] in ("both", arm)]
        require(len(training) == 648 and len(shared) == 216, "Coverage budget mismatch")
        limits[arm] = {view: _cut(training, view) for view in ("depth", "jepa")}
        data = dict(train=training, validation=shared)
        inventory = {k: digest([r["id"] for r in v]) for k, v in data.items()}
        for view in VIEWS:
            keys = []
            for seed in sorted(plan["fit_seeds"]):
                key = f"{arm}-{view}-{seed}"
                best, last, stat = _run(torch, device, view, seed, data, plan["epochs"], inventory)
                write(target / f"{key}-last.json", last)
                write(target / f"{key}.json", best)
                checkpoints[key] = dict(**stat, epoch=best["epoch"], validation_u=best["validation_u"])
                name = f"{arm}/{view}-{seed}"
                active[name], hashes[name] = key, best["sha256"]
                keys.append(name)
            picked = max(keys, key=lambda k: checkpoints[active[k]]["validation_u"])
            name = f"{arm}/{view}"
            active[name], hashes[name] = active[picked], hashes[picked]
            selected[name] = dict(checkpoint=active[name], epoch=checkpoints[active[name]]["epoch"],
                                  validation_u=checkpoints[active[name]]["validation_u"])
            print(name, selected[name], flush=True)
    write(target / "training.json", dict(runs=checkpoints, torch=str(torch.__version__), device=device,
          peak_allocated=torch.cuda.max_memory_allocated() if device == "cuda" else None))
    write(target / "freeze.json", dict(protocol=digest(spec), cuts=limits, selected=selected,
                                       source=file_hash(Path(__file__)),
                                       development=file_hash(root / "dev.jsonl"), active=active, hashes=hashes))


def _paired(rows, repeats):
    values, checks, ok = {}, {}, {}
    methods = {}
    for name in rows[0]["frozen"]:
        actions = [r["frozen"][name]["action"] for r in rows]
        methods[name] = metrics(rows, actions)
        for column, fn in ((values, utility), (checks, lambda p, a: int(a == "inspect")),
                           (ok, lambda p, a: int(p["ok"]))):
            column[name] = [fn(r["outcomes"][a], a) for r, a in zip(rows, actions)]
    contrasts = {}
    pairs = [(f"varied/{v}", f"grid/{v}") for v in (*VIEWS, "cut_depth", "cut_jepa")]
    pairs += [("varied/joint", name) for name in ("varied/surface", "varied/cut_jepa", "threshold", "visual")]
    for left, right in pairs:
        result = {}
        for field, table in (("utility", values), ("inspection_rate", checks), ("success_rate", ok)):
            diff = [a - b for a, b in zip(table[left], table[right])]
            result[field] = dict(gain=sum(diff) / len(diff), ci95=grouped_interval(rows, diff, repeats))
        contrasts[f"{left} vs {right}"] = result
    return dict(methods=methods, contrasts=contrasts)


def report(root):
    spec = _spec(root)
    seen = {}
    list(_load(root, "dev", seen))
    rows = list(_load(root, "test", seen))
    result = dict(author="ZZH", protocol=digest(spec), freeze=file_hash(root / "fit/freeze.json"),
                  test=file_hash(root / "test.jsonl"))
    for part in ("positive", "zero", "all"):
        subset = [row for row in rows if part == "all" or (row["force_n"] > 0) == (part == "positive")]
        data = result[part] = _paired(subset, spec["plan"]["bootstrap"])
        print(part, data["contrasts"]["varied/joint vs grid/joint"])
    path = root / "summary.json"
    if path.exists():
        require(read(path) == result, "Reported coverage metrics changed")
    else:
        write(path, result)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=("dev", "fit", "test", "report"))
    cli.add_argument("--root", required=True, type=Path)
    cli.add_argument("--workers", type=int, default=1)
    cli.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    args = cli.parse_args(argv)
    if args.stage in ("dev", "test"):
        collect(args.root, args.stage, args.workers)
    elif args.stage == "fit":
        fit(args.root, args.device)
    else:
        report(args.root)


if __name__ == "__main__":
    main()
