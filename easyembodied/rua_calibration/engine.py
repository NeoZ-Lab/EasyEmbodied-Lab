"""Paired, unseen Panda snapshots and a separate local worker with no access to branch labels."""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from contextlib import redirect_stdout
from importlib.metadata import version
from multiprocessing import get_context
import platform
import sys

from .. import rua_local
from ..config import require
from ..intervention.collect import trial
from ..intervention.integrity import validate
from ..intervention.study import file_hash, read, write
from ..records import digest, encode, local_sources
from ..rua_study.inference import _run, validate_pair
from ..rua_study.study import _init, lines
from .plan import ARMS, LAYOUTS, NATIVE, WEIGHTS, cases, freeze, manifest, visible


def _collect(item):
    return trial(*item, choose=freeze)


def queue_for(rows, development):
    old = development["cases"]
    unavailable = {name: {r[k] for r in old} for name, k in
                   (("family", "family"), ("wrist_sha256", "wrist"), ("start", "start"),
                    ("observation_sha256", "observation"))}
    queue, families, wrists = {}, {}, {}
    for row, (seed, f) in zip(rows, cases(), strict=True):
        validate(row)
        require(row["id"] == f"pulse-{seed}-{f}" and row["reset_seed"] == seed and row["force_n"] == f
                and row["advice"] is None and row["frozen"] == freeze(row["observation"]),
                "Unregistered observation or force")
        require(all(row[k] not in blocked for k, blocked in unavailable.items()), "Development overlap")
        require(families.setdefault(seed, row["family"]) == row["family"]
                and wrists.setdefault(seed, row["wrist_sha256"]) == row["wrist_sha256"],
                "Different resets or earlier views within one layout")
        for e in visible(row["observation"]).values():
            queue[digest(e)] = e
    require(len(set(families.values())) == len(set(wrists.values())) == len(LAYOUTS), "Duplicate layout")
    return [dict(id=k, evidence=queue[k]) for k in sorted(queue)]


def collect(root, workers):
    from panda_lab import assets
    require(1 <= workers <= 5, "Use one to five workers")
    spec = manifest(root)
    dev = read(root / "development.json")
    assets.verify(assets.directory())
    todo = cases()
    rows = []
    with (root / "physics.jsonl").open("x", encoding="utf-8") as out, ProcessPoolExecutor(
            max_workers=workers, initializer=_init, mp_context=get_context("spawn")) as pool:
        for i, row in enumerate(pool.map(_collect, todo), 1):
            rows.append(row)
            print(encode(row), file=out, flush=True)
            if i % 10 == 0 or i == len(todo):
                print(f"MuJoCo {i}/{len(todo)}", flush=True)
    queue = queue_for(rows, dev)
    with (root / "requests.jsonl").open("x", encoding="utf-8") as out:
        for item in queue:
            print(encode(item), file=out)
    meta = dict(manifest=digest(spec), sources=digest(spec["sources"]), files=dev["files"],
                cases=len(rows), distinct_inputs=len(queue), requests=file_hash(root / "requests.jsonl"),
                physics=file_hash(root / "physics.jsonl"), versions=dict(python=platform.python_version(),
                mujoco=version("mujoco"), numpy=version("numpy")))
    write(root / "collection.json", meta)
    return meta


def load_queue(root):
    """Only a metadata ticket and a digest-sorted queue are read by the inference process."""
    meta = read(root / "collection.json")
    path = root / "requests.jsonl"
    require(meta["sources"] == digest(local_sources(*NATIVE)) and meta["requests"] == file_hash(path),
            "Worker sources or inputs changed")
    queue = lines(path)
    require(0 < len(queue) == meta["distinct_inputs"] <= len(cases()) * len(ARMS)
            and [q["id"] for q in queue] == sorted({q["id"] for q in queue}), "Partial or repeated requests")
    for q in queue:
        require(set(q) == {"id", "evidence"} and q["id"] == digest(q["evidence"]), "Input digest mismatch")
        e = q["evidence"].copy()
        if "surface_mm" in e:
            mm = e.pop("surface_mm")
            require(e["peak"] is None and type(mm) in (int, float) and 0 <= mm <= 5000,
                    "Bad surface observation")
        require("lead_ticks" not in e, "Only tick 72 is permitted")
        rua_local._validate(dict(id=q["id"], evidence=e))
    return queue, meta


def infer(root, model):
    queue, meta = load_queue(root)
    require(not (root / "votes.jsonl").exists(), "Prior votes exist")
    with redirect_stdout(sys.stderr):
        worker = rua_local._Worker(model, batch=False, warmup=2)
        require(worker.model_sha == WEIGHTS and worker.ready["files"] == meta["files"],
                "Checkpoint or processor differs from development")
        versions = {p: version(p) for p in ("torch", "transformers", "accelerate", "safetensors", "numpy", "Pillow")}
        ready = dict(**worker.ready, versions=dict(python=platform.python_version(), **versions))
        with (root / "votes.jsonl").open("x", encoding="utf-8") as out:
            print(encode(ready), file=out, flush=True)
            for i, item in enumerate(queue, 1):
                reply = _run(worker, item)
                validate_pair(reply, item)
                print(encode(reply), file=out, flush=True)
                if i % 10 == 0 or i == len(queue):
                    print(f"Fast-RUA {i}/{len(queue)}", flush=True)
    return dict(distinct_inputs=len(queue), forwards=2 * len(queue))
