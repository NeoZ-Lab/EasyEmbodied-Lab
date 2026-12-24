"""Register an input ablation and seal observations before each pair of rollouts."""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from importlib.metadata import version
import json
from math import isfinite
from multiprocessing import get_context
import platform

from .. import rua_local
from ..config import require
from ..intervention.collect import trial
from ..intervention.integrity import validate
from ..intervention.study import COST, ORIGIN, file_hash, read, row_key, write
from ..records import digest, encode, local_sources

ARMS = ("blind", "capped", "uncapped", "surface")
FORCES = (0, 0.7, 1.06)
WEIGHTS = "9df2b14eab3608b60ad6dbdf07471ec4c2b64304561edd988aeeeb713123aab2"
SURFACE = (" Over the last 18 control ticks, the centroid of the visible cup surface moved "
           "{mm:.1f} mm horizontally in a fixed depth camera. This can include visibility changes.")
SOURCES = (*ORIGIN, "easyembodied/intervention/collect.py", "easyembodied/intervention/study.py",
           "easyembodied/intervention/integrity.py", "easyembodied/intervention/evaluation.py",
           "easyembodied/rua_local.py", "playground/cup_infer.py", "playground/cup_policy.py",
           "easyembodied/rua_study/study.py", "easyembodied/rua_study/inference.py")


def protocol(layouts=12):
    require(type(layouts) is int and 1 <= layouts <= 200, "Use 1 to 200 layouts")
    return dict(schema=1, author="ZZH", layouts=layouts, first=8000, forces_n=list(FORCES),
                tick=72, hz=25, observations=[54, 72], arms=list(ARMS), ceiling=6,
                surface_prompt=SURFACE, peak_digits=3, surface_digits=1,
                order=["reuse", "inspect"], reverse=["inspect", "reuse"],
                decision="Require two strict matching winners. On any exact tie or split, reuse.",
                controls=["reuse", "inspect", "displacement_mm > 8", "uncapped_peak > 1"],
                primary="uncapped minus blind, paired success difference",
                secondary=["uncapped minus capped", "surface minus blind", "uncapped minus JEPA rule",
                           "surface minus visual rule", "each condition minus reuse"],
                diagnostics=["ballots", "agreement", "veto", "action changes", "rescue", "harm",
                             "utility before inference cost", "one-order and tie sensitivity"],
                utility=COST, bootstrap=dict(unit="layout", seed=773, repeats=4000),
                pairing="offline replay of fresh serial votes on two MuJoCo continuations per snapshot",
                dedup="identical visible input at prompt precision, sorted by input digest",
                model="Fast-RUA-4B-SFT", weights_sha256=WEIGHTS, bf16=True, batch=False, warmup=2,
                sources=local_sources(*SOURCES))


def register(root, layouts):
    spec = protocol(layouts)
    root.mkdir(parents=True, exist_ok=False)
    write(root / "manifest.json", spec)
    return dict(manifest=digest(spec), cases=layouts * len(FORCES))


def manifest(root):
    spec = read(root / "manifest.json")
    require(spec == protocol(spec["layouts"]), "Registered plan or sources changed")
    return spec


def cases(spec):
    return [(i, f) for i in range(spec["first"], spec["first"] + spec["layouts"]) for f in FORCES]


def inputs(obs):
    """No identifiers, trajectories, labels or post-decision measurements enter any prompt."""
    if not isinstance(obs, dict):
        obs = asdict(obs)
    base = rua_local.request("cup", obs)["evidence"]
    peak, mm = base["peak"], obs["displacement_mm"]
    require(peak is not None and obs["prompt_peak"] == round(min(peak, 6.), 3)
            and type(mm) in (float, int) and isfinite(mm) and 0 <= mm <= 5000, "Missing telemetry")
    blind = dict(base, peak=None)
    return dict(blind=blind, capped=dict(base, peak=obs["prompt_peak"]),
                uncapped=dict(base, peak=round(peak, 3)), surface=dict(blind, surface_mm=round(mm, 1)))


def freeze(obs):
    return {name: digest(e) for name, e in inputs(obs).items()}


def decide(pair):
    """Preserve the native first-letter tiebreak for auditing, then apply the stricter veto."""
    votes = pair["runs"]
    tie = any(v["scores"]["inspect"] == v["scores"]["reuse"] for v in votes)
    split = pair["normal"] != pair["reverse"]
    reason = "tie" if tie else "split" if split else "agreed"
    return dict(normal=pair["normal"], reverse=pair["reverse"], proposal=pair["tool"],
                tie=tie, split=split, reason=reason, action=pair["tool"] if reason == "agreed" else "reuse")


def controls(obs):
    return dict(reuse="reuse", inspect="inspect",
                visual="inspect" if obs["displacement_mm"] > 8 else "reuse",
                jepa="inspect" if obs["ratio"] > 1 else "reuse")


def _init():
    from panda_lab import experiment
    experiment.configure()


def _collect(item):
    return trial(*item, choose=freeze)


def requests(rows, spec):
    families, queue = {}, {}
    for row, (seed, force) in zip(rows, cases(spec), strict=True):
        validate(row)
        require(row["id"] == row_key(seed, force) and row["reset_seed"] == seed and row["force_n"] == force
                and row["advice"] is None and row["frozen"] == freeze(row["observation"]),
                "Unregistered case or changed observation")
        require(families.setdefault(seed, row["family"]) == row["family"], "Different resets across forces")
        for e in inputs(row["observation"]).values():
            queue[digest(e)] = e
    require(len(set(families.values())) == spec["layouts"], "Repeated physical layout")
    return [dict(id=k, evidence=queue[k]) for k in sorted(queue)]


def lines(path):
    with path.open(encoding="utf-8") as f:
        return [json.loads(line, object_pairs_hook=rua_local._distinct) for line in f]


def collect(root, workers):
    from panda_lab import assets

    require(1 <= workers <= 5, "Choose 1 to 5 workers")
    spec = manifest(root)
    assets.verify(assets.directory())
    todo = cases(spec)
    rows = []
    with (root / "physics.jsonl").open("x", encoding="utf-8") as f, ProcessPoolExecutor(
            max_workers=workers, initializer=_init, mp_context=get_context("spawn")) as pool:
        for i, row in enumerate(pool.map(_collect, todo), 1):
            rows.append(row)
            print(encode(row), file=f, flush=True)
            if i % 6 == 0 or i == len(todo):
                print(f"MuJoCo {i}/{len(todo)}", flush=True)
    queue = requests(rows, spec)
    with (root / "requests.jsonl").open("x", encoding="utf-8") as f:
        for req in queue:
            print(encode(req), file=f)
    result = dict(manifest=digest(spec), cases=len(rows), inputs=len(queue),
                  physics=file_hash(root / "physics.jsonl"), requests=file_hash(root / "requests.jsonl"),
                  versions=dict(python=platform.python_version(), mujoco=version("mujoco"), numpy=version("numpy")))
    write(root / "collection.json", result)
    return result


def load_queue(root):
    """The inference stage can run with physics.jsonl entirely absent."""
    spec, meta = manifest(root), read(root / "collection.json")
    path = root / "requests.jsonl"
    require(meta["manifest"] == digest(spec) and meta["requests"] == file_hash(path),
            "Input file or manifest changed")
    queue = lines(path)
    require(0 < len(queue) == meta["inputs"] <= len(ARMS) * len(cases(spec))
            and [q["id"] for q in queue] == sorted(set(q["id"] for q in queue)), "Invalid request queue")
    for row in queue:
        e = dict(row["evidence"])
        if "surface_mm" in e:
            mm = e.pop("surface_mm")
            require(e["peak"] is None and type(mm) in (float, int) and 0 <= mm <= 5000,
                    "Invalid visible displacement")
        require(set(row) == {"id", "evidence"} and "lead_ticks" not in e
                and row["id"] == digest(row["evidence"]), "Unbound observation")
        rua_local._validate(dict(id=row["id"], evidence=e))
    return queue
