"""Stop at frame 60. Seal all methods before simulating any future test target."""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from importlib.metadata import version
from multiprocessing import get_context
from time import perf_counter

from ..jepa_study.collect import _prefix, _render
from ..jepa_study.design import EARLY, SIZE, TICKS, check, digest, file_hash, read, write
from .model import (END, METHODS, _load, _save, check_groups, frozen, pairs, predict_depth,
                    predict_rgb, rgb_controls)


def _hash(rgb, surface):
    return dict(first_frame=sha256(rgb[0].tobytes()).hexdigest(),
                early_clip=sha256(rgb.tobytes()).hexdigest(), depth=sha256(surface.tobytes()).hexdigest())


def _early(pair):
    import numpy as np
    from panda_lab.experiment import fingerprint
    from panda_lab.explore import tray_world
    from playground.features import observation
    from playground.timeline import Snapshot

    seed, force = pair
    world = tray_world(force)(scene="home", seed=seed, mode="auto",
                              challenge="shift" if force else "normal")
    world.answers = []
    family = fingerprint(Snapshot(world))
    rgb, surface = [], []
    while world.frame < EARLY[-1]:
        check(not world.terminal, "Early termination")
        world.advance()
        if world.frame in EARLY:
            state = observation(world)
            check(state[13] > 0, "Invisible cup")
            rgb.append(_render(world))
            surface.append(state[10:12])
    check(world.frame == EARLY[-1] and len(rgb) == 4, "Capture must stop at tick 60")
    rgb, surface = np.stack(rgb), np.stack(surface)
    row = dict(seed=seed, force_N=force, family=family, **_hash(rgb, surface))
    return row, rgb, surface


def _measure(row):
    _, other, rgb, surface = _prefix(row["seed"], row["force_N"])
    early = [TICKS.index(t) for t in EARLY]
    check(other["family"] == row["family"] and _hash(rgb[early], surface[early]) ==
          {k: row[k] for k in ("first_frame", "early_clip", "depth")},
          "Replay changed early camera or depth samples")
    return surface[TICKS.index(END)]


def _simulate(func, tasks, workers):
    from panda_lab import assets, experiment

    check(1 <= workers <= 8, "Choose 1 to 8 CPU workers")
    assets.verify(assets.directory())
    with ProcessPoolExecutor(max_workers=workers, initializer=experiment.configure,
                             mp_context=get_context("spawn")) as pool:
        for i, result in enumerate(pool.map(func, tasks), 1):
            if i % 40 == 0:
                print(func.__name__, i, "/", len(tasks), flush=True)
            yield result


def observe(ref, out, workers):
    import numpy as np

    start = perf_counter()
    seal = frozen(ref, out)
    check(not (out / "test.json").exists(), "Test already captured")
    rows, images, depth = zip(*_simulate(_early, pairs(), workers))
    check_groups(ref, rows)
    _save(out / "test.npz", dict(rgb=np.stack(images), surface=np.stack(depth)))
    record = dict(freeze=seal, rows=rows, data=file_hash(out / "test.npz"),
                  versions={k: version(k) for k in ("mujoco", "numpy")}, seconds=perf_counter() - start)
    write(out / "test.json", record)
    return dict(cases=len(rows), last_tick=EARLY[-1], seconds=record["seconds"])


def inputs(ref, out):
    import numpy as np

    meta = read(out / "test.json")
    check(meta["freeze"] == frozen(ref, out) and meta["data"] == file_hash(out / "test.npz"),
          "Test or frozen model changed")
    check_groups(ref, meta["rows"])
    data = _load(out / "test.npz")
    rgb, xy = data["rgb"], data["surface"]
    n = len(meta["rows"])
    check(set(data) == {"rgb", "surface"} and rgb.shape == (n, 4, SIZE, SIZE, 3) and rgb.dtype == np.uint8
          and xy.shape == (n, 4, 2) and np.isfinite(xy).all(), "Unexpected early data")
    for row, clip, positions in zip(meta["rows"], rgb, xy):
        check(row == dict(seed=row["seed"], force_N=row["force_N"], family=row["family"],
                          **_hash(clip, positions)), "Changed observation or unexpected metadata")
    return meta, rgb, xy


def _infer(ref, out, rgb, checkpoint, source):
    import numpy as np
    from ..jepa_study.encoder import encoder, features

    original = read(ref / "freeze.json")["runtime"]
    batch = original["batch"]
    clips = {"video": rgb, "last": rgb[:, [3] * 4], "reversed": rgb[:, ::-1]}
    blocks = {}
    with encoder(source, checkpoint, batch) as (net, info):
        for k in ("revision", "source_files", "checkpoint", "versions", "dtype", "batch"):
            check(info[k] == original[k], f"Changed encoder {k}")
        for name, array in clips.items():
            blocks[name] = np.concatenate([features(net, array[i:i+batch]) for i in range(0, len(array), batch)])
            print("V-JEPA", name, len(array), flush=True)
    _save(out / "embeddings.npz", blocks)
    return blocks, info


def _predictions(out, rgb, xy, blocks):
    import numpy as np

    heads = _load(out / "heads.npz")
    check(set(blocks) == {"video", "last", "reversed"}
          and all(x.shape == (len(rgb), 2816) and np.isfinite(x).all() for x in blocks.values()),
          "Unexpected embeddings")
    predictions = predict_rgb({**rgb_controls(rgb), **blocks}, {k: v for k, v in heads.items() if k != "depth"})
    predictions.update(predict_depth(xy, heads["depth"]))
    check(set(predictions) == set(METHODS)
          and all(x.shape == (len(rgb), 2) and np.isfinite(x).all() for x in predictions.values()),
          "Missing or bad predictions")
    return predictions


def predict(ref, out, checkpoint, source):
    start = perf_counter()
    check(not any((out / p).exists() for p in ("predictions.json", "measure-start.json", "future.npz")),
          "Test already predicted or revealed")
    meta, rgb, xy = inputs(ref, out)
    blocks, info = _infer(ref, out, rgb, checkpoint, source)
    predictions = _predictions(out, rgb, xy, blocks)
    _save(out / "predictions.npz", predictions)
    receipt = dict(inputs=digest(meta), embeddings=file_hash(out / "embeddings.npz"),
                   predictions=file_hash(out / "predictions.npz"), encoder=info, seconds=perf_counter() - start)
    write(out / "predictions.json", receipt)
    return dict(clips=len(rgb) * len(blocks), seconds=receipt["seconds"], peak_mib=info["peak_reserved_mib"])


def verified(ref, out):
    import numpy as np

    meta, rgb, xy = inputs(ref, out)
    record = read(out / "predictions.json")
    check(record["inputs"] == digest(meta) and record["predictions"] == file_hash(out / "predictions.npz")
          and record["embeddings"] == file_hash(out / "embeddings.npz"), "Changed predictions or features")
    expected = _predictions(out, rgb, xy, _load(out / "embeddings.npz"))
    saved = _load(out / "predictions.npz")
    check(set(saved) == set(expected), "Prediction inventory changed")
    for k in expected:
        np.testing.assert_allclose(saved[k], expected[k], rtol=0, atol=1e-8)
    return meta, xy[:, -1], saved, record


def measure(ref, out, workers):
    import numpy as np

    meta, _, _, record = verified(ref, out)
    check(meta["versions"] == {k: version(k) for k in meta["versions"]}, "Replay environment differs")
    ticket = dict(predictions=digest(record), n=len(meta["rows"]), tick=END)
    write(out / "measure-start.json", ticket)
    start = perf_counter()
    future = np.stack(list(_simulate(_measure, meta["rows"], workers)))
    _save(out / "future.npz", dict(surface=future))
    write(out / "future.json", dict(**ticket, future=file_hash(out / "future.npz"), seconds=perf_counter() - start))
    return ticket
