"""Learn two displacement components, independent of the earlier binary probe."""
from __future__ import annotations

from pathlib import Path

from ..jepa_study.design import (EARLY, HELD_OUT, RIDGES, SIZE, TICKS, check, digest, file_hash,
                                 read, verify_data, verify_groups, write)
from ..jepa_study.probe import verify_fit

SEEDS = range(7500, 7540)
END = 72
TRAINED = ("video", "last", "pixels", "track", "depth")
RGB = ("video", "last", "pixels", "track", "reversed", "rgb_cv")
METHODS = (*RGB, "zero", "prior", "depth", "depth_cv")
SCALE = 1000 * 2 * .255 * (.55 - .040) / (SIZE - 1)
FACTOR = (END - EARLY[-1]) / (EARLY[-1] - EARLY[0])
LINER = (109, 201, 180)


def pairs():
    return [(seed, force) for seed in SEEDS for force in HELD_OUT]


def plan(ref):
    path = Path(__file__).resolve().parent
    source = verify_fit(ref)
    return dict(schema=1, author="ZZH", training_digest=digest(source), test_seeds=list(SEEDS),
                force_N=list(HELD_OUT), input_ticks=list(EARLY), target_tick=END, hz=25,
                quantity="visible depth surface XY at 72 minus XY at 60, mm",
                metric="Euclidean error of predicted XY displacement, mm",
                primary="mean error(video) minus mean error(pixels), paired by layout",
                bootstrap=dict(unit="reset", draws=4000, seed=6731, percentiles=[2.5, 97.5]),
                ridges=list(RIDGES), trained=list(TRAINED), rgb=list(RGB), methods=list(METHODS),
                fit="train-centered two-output ridge, lowest validation mean Euclidean error, larger ridge on tie",
                velocity=dict(color=list(LINER), mm_per_pixel=SCALE, factor=FACTOR),
                source={name: file_hash(path / name) for name in ("model.py", "sensors.py")},
                reference_test_index=file_hash(ref / "test.json"))


def _save(path, arrays):
    import numpy as np
    with path.open("xb") as out:
        np.savez_compressed(out, **arrays)


def _load(path):
    import numpy as np
    with np.load(path, allow_pickle=False) as data:
        return {k: data[k] for k in data.files}


def _history(xy):
    """Three observed offsets and their squares, paired with endpoint velocity."""
    import numpy as np

    check(xy.ndim == 3 and xy.shape[1:] == (4, 2), "Four observed XY positions required")
    d = xy[:, 1:].astype(np.float64) - xy[:, :1]
    return np.column_stack((d.reshape(len(d), -1), (d ** 2).reshape(len(d), -1))), d[:, -1] * FACTOR


def rgb_controls(rgb):
    """Use RGB alone. The fixed liner colour is specific to this scene."""
    import numpy as np

    check(rgb.shape[1:] == (4, SIZE, SIZE, 3) and rgb.dtype == np.uint8, "Expected early RGB only")
    pixels, centers = [], []
    for i in range(0, len(rgb), 32):
        batch = rgb[i:i+32]
        x = batch.astype(np.float32) / 255.
        coarse = x.reshape(len(x), 4, SIZE // 8, 8, SIZE // 8, 8, 3).mean(axis=(3, 5))
        pixels.append(coarse.reshape(len(x), -1))
        mask = (batch == LINER).all(-1)
        n = mask.sum(axis=(2, 3))
        check(n.min() > 0, "Cup liner not visible")
        coord = np.arange(SIZE, dtype=np.float64)
        u = mask.sum(2) @ coord / n
        v = mask.sum(3) @ coord / n
        centers.append(np.stack((u, -v), -1) * SCALE)
    shape, cv = _history(np.concatenate(centers))
    return dict(pixels=np.concatenate(pixels), track=shape, rgb_cv=cv)


def depth_controls(surface):
    history, cv = _history(surface.astype("float64") * 1000.)
    return dict(depth=history, depth_cv=cv)


def target(surface):
    check(surface.shape[1:] == (len(TICKS), 2), "Expected reference surface track")
    xy = surface.astype("float64")
    return 1000. * (xy[:, TICKS.index(END)] - xy[:, TICKS.index(EARLY[-1])])


def development(ref, split):
    import numpy as np

    check(split in ("train", "validation"), "Use the sealed development partitions only")
    idx = [TICKS.index(t) for t in EARLY]
    with np.load(ref / f"{split}.npz", allow_pickle=False) as data:
        xy = data["surface"]
        inputs = rgb_controls(data["rgb"][:, idx])
    with np.load(ref / f"{split}-features.npz", allow_pickle=False) as features:
        check(np.array_equal(inputs["pixels"], features["pixels"]), "Reference pixel control changed")
        inputs.update(video=features["video"], last=features["last"])
    inputs.update(depth_controls(xy[:, idx]))
    return inputs, target(xy)


def fit_view(x, y, validation, truth):
    import numpy as np

    x, validation = x.astype(np.float64), validation.astype(np.float64)
    mu, bias = x.mean(0), y.mean(0)
    scale = np.sqrt(np.square(x - mu).sum(1).mean())
    check(scale > 0 and y.shape == (len(x), 2), "Invalid training data")
    x = (x - mu) / scale
    dual = x.shape[1] > len(x)
    gram = x @ x.T if dual else x.T @ x
    right = y - bias if dual else x.T @ (y - bias)
    candidates = []
    for ridge in RIDGES:
        coef = np.linalg.solve(gram + ridge * np.eye(len(gram)), right)
        w = (x.T @ coef if dual else coef) / scale
        intercept = bias - mu @ w
        error = float(np.linalg.norm(validation @ w + intercept - truth, axis=1).mean())
        candidates.append((error, ridge, np.vstack((w, intercept))))
    error, ridge, head = min(candidates, key=lambda t: (t[0], -t[1]))
    return head, dict(dim=x.shape[1], ridge=ridge, validation_mm=error,
                      candidates_mm=[c[0] for c in candidates])


def solve(ref):
    (train, y), (val, truth) = [development(ref, s) for s in ("train", "validation")]
    heads, stats = {"prior": y.mean(0)}, {}
    for name in TRAINED:
        heads[name], stats[name] = fit_view(train[name], y, val[name], truth)
    return heads, stats


def fit(ref, out):
    check(not (out / "test.json").exists(), "Freeze heads before test capture")
    spec = plan(ref)
    write(out / "protocol.json", spec)
    weights, stats = solve(ref)
    _save(out / "heads.npz", weights)
    write(out / "freeze.json", dict(protocol=digest(spec), heads=file_hash(out / "heads.npz"),
                                     selection=stats))
    return {k: round(s["validation_mm"], 4) for k, s in stats.items()}


def frozen(ref, out, refit=False):
    import numpy as np

    spec = read(out / "protocol.json")
    freeze = read(out / "freeze.json")
    check(spec == plan(ref) and freeze["protocol"] == digest(spec)
          and freeze["heads"] == file_hash(out / "heads.npz"), "Design or heads changed")
    if refit:
        heads, stats = solve(ref)
        stored = _load(out / "heads.npz")
        check(set(stored) == set(heads), "Changed predictor inventory")
        for k, value in heads.items():
            np.testing.assert_allclose(value, stored[k], rtol=1e-7, atol=1e-8)
        for k, value in stats.items():
            saved = freeze["selection"][k]
            check(saved["ridge"] == value["ridge"] and saved["dim"] == value["dim"], "Refit changed choice")
            np.testing.assert_allclose(value["candidates_mm"], saved["candidates_mm"], rtol=1e-8)
            np.testing.assert_allclose(value["validation_mm"], saved["validation_mm"], rtol=1e-8)
    return digest(freeze)


def predict_rgb(arrays, heads):
    import numpy as np

    check(set(arrays) == set(RGB), "Unexpected input to the RGB forecaster")
    n = len(arrays["video"])
    preds = dict(zero=np.zeros((n, 2)), prior=np.tile(heads["prior"], (n, 1)), rgb_cv=arrays["rgb_cv"])
    for k in ("video", "last", "pixels", "track", "reversed"):
        head = heads["video" if k == "reversed" else k]
        preds[k] = arrays[k].astype(np.float64) @ head[:-1] + head[-1]
    return preds


def predict_depth(early, head):
    arrays = depth_controls(early)
    return dict(depth=arrays["depth"] @ head[:-1] + head[-1], depth_cv=arrays["depth_cv"])


def check_groups(ref, rows):
    previous = [verify_data(ref, s) for s in ("train", "validation")]
    previous.append(read(ref / "test.json"))
    check([(r["seed"], r["force_N"]) for r in rows] == pairs(), "Unbalanced test grid")
    check(not {r["seed"] for part in previous for r in part["rows"]}.intersection(SEEDS),
          "Repeated reference seed")
    verify_groups([*previous, dict(rows=rows)])
    groups = {}
    for row in rows:
        val = (row["family"], row["first_frame"])
        check(groups.setdefault(row["seed"], val) == val, "Starting layout differs across force levels")
    check(len({v[0] for v in groups.values()}) == len(SEEDS), "Duplicate test reset")
