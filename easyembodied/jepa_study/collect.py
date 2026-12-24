"""Collect causal RGB and depth. Only replay a test fork after its choices are sealed."""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from importlib.metadata import version
from multiprocessing import get_context
from time import perf_counter

from .design import (EARLY, EYE, HALF_WIDTH, SIZE, TICKS, check, digest, file_hash, pairs,
                     protocol, read, verify_data, verify_groups, write)


def _render(world):
    """Fixed pinhole rendering with scene colours, excluding robot and collision geoms."""
    import mujoco as mj
    import numpy as np
    from playground.optic import calibration

    rays = calibration(HALF_WIDTH, HALF_WIDTH, SIZE)
    ids = np.empty(len(rays), np.int32)
    dist = np.empty(len(rays))
    mj.mj_multiRay(world.m, world.d, np.asarray(EYE), rays.ravel(),
                   np.array([1, 0, 0, 0, 0, 0], np.uint8), 1, -1, ids, dist, len(rays), 1.5)
    rgb = np.rint(world.m.geom_rgba[ids, :3] * 255).astype(np.uint8)
    rgb[ids < 0] = (235, 240, 232)
    return rgb.reshape(SIZE, SIZE, 3)


def _prefix(seed, force):
    import numpy as np
    from panda_lab.experiment import fingerprint
    from panda_lab.explore import tray_world
    from playground.features import observation
    from playground.practice import question
    from playground.timeline import Snapshot

    world = tray_world(force)(scene="home", seed=seed, mode="auto",
                              challenge="shift" if force else "normal")
    world.answers = []
    family = fingerprint(Snapshot(world))
    frames, xy = [], []
    while not (q := question(world)):
        check(not world.terminal and world.frame < 72, "Expected pre-grasp fork at tick 72")
        world.advance()
        if world.frame in TICKS:
            frames.append(_render(world))
            features = observation(world)
            check(features[13] > 0, "Missing visible cup surface")
            xy.append(features[10:12])
    check(world.frame == 72 and q["id"] == "cup" and tuple(q["choices"]) == ("reuse", "inspect")
          and len(frames) == len(TICKS), "Unexpected observation boundary")
    snap = Snapshot(world)
    rgb, surface = np.stack(frames), np.stack(xy)
    early = rgb[[TICKS.index(t) for t in EARLY]]
    row = dict(seed=seed, force_N=force, family=family, start=fingerprint(snap),
               first_frame=sha256(rgb[0].tobytes()).hexdigest(),
               early_clip=sha256(early.tobytes()).hexdigest(),
               sensors=sha256(rgb.tobytes() + surface.tobytes()).hexdigest())
    return snap, row, rgb, surface


def _job(arg):
    from panda_lab.experiment import branch

    seed, force, mode, expected = arg
    snap, row, rgb, surface = _prefix(seed, force)
    if mode == "replay":
        check(row == expected, "Test prefix does not reproduce committed sensors and state")
    if mode != "test":
        row["outcomes"] = {k: branch(snap, k) for k in ("reuse", "inspect")}
        check(all(p["start"] == row["start"] for p in row["outcomes"].values()),
              "Physical branch started elsewhere")
    if mode == "replay":
        return row
    return row, rgb, surface


def _simulate(tasks, workers):
    from panda_lab import assets, experiment

    check(1 <= workers <= 8, "Choose 1 to 8 CPU workers")
    assets.verify(assets.directory())
    with ProcessPoolExecutor(max_workers=workers, initializer=experiment.configure,
                             mp_context=get_context("spawn")) as pool:
        for i, result in enumerate(pool.map(_job, tasks), 1):
            if i % 40 == 0 or i == len(tasks):
                print(f"{tasks[0][2]} {i}/{len(tasks)}", flush=True)
            yield result


def collect(root, split, workers):
    import numpy as np

    spec = protocol(root)
    freeze = None
    previous = []
    if split == "test":
        from .probe import verify_fit
        freeze = digest(verify_fit(root))
        previous = [verify_data(root, s) for s in ("train", "validation")]
    elif split == "validation":
        previous = [verify_data(root, "train")]
    tasks = [(s, f, split, None) for s, f in pairs(split)]
    start = perf_counter()
    rgb = np.empty((len(tasks), len(TICKS), SIZE, SIZE, 3), np.uint8)
    surface = np.empty((len(tasks), len(TICKS), 2), np.float32)
    rows = []
    path = root / f"{split}.npz"
    with path.open("xb") as out:
        for i, (row, rgb[i], surface[i]) in enumerate(_simulate(tasks, workers)):
            rows.append(row)
        verify_groups([*previous, dict(rows=rows)])
        np.savez_compressed(out, rgb=rgb, surface=surface)
    meta = dict(split=split, protocol=digest(spec), freeze=freeze, rows=rows,
                data=file_hash(path), seconds=perf_counter() - start,
                versions={k: version(k) for k in ("numpy", "mujoco")})
    write(root / f"{split}.json", meta)
    return dict(split=split, cases=len(rows), labels=split != "test", data=meta["data"])


def replay(root, workers):
    from .probe import verify_predictions

    decisions = verify_predictions(root)
    test = verify_data(root, "test")
    check({k: version(k) for k in test["versions"]} == test["versions"],
          "Replay must use the capture environment")
    tasks = [(r["seed"], r["force_N"], "replay", r) for r in test["rows"]]
    start = perf_counter()
    ticket = dict(predictions=digest(decisions), cases=len(tasks))
    write(root / "replay-start.json", ticket)
    results = list(_simulate(tasks, workers))
    write(root / "outcomes.json", dict(**ticket, rows=results, seconds=perf_counter() - start))
    return ticket
