"""Fixed views, GPU ridge probes and a separate label-free prediction pass."""
from __future__ import annotations

from hashlib import sha256
from time import perf_counter

from .design import (EARLY, HERE, REVERSED, RIDGES, SIZE, TICKS, VIEWS, check, digest,
                     file_hash, protocol, read, verify_data, verify_groups, views, write)


def _sources():
    return {k: file_hash(HERE / k) for k in ("encoder.py", "probe.py")}


def _take(data, ticks):
    return data[:, [TICKS.index(t) for t in ticks]]


def controls(rgb, surface):
    """Only the four early times. Absolute RGB changes include the first/last pair."""
    import numpy as np

    x = _take(rgb, EARLY).astype(np.float32) / 255.
    coarse = x.reshape(len(x), 4, SIZE // 8, 8, SIZE // 8, 8, 3).mean(axis=(3, 5))
    delta = np.abs(x[:, [1, 2, 3, 3]] - x[:, [0, 1, 2, 0]]).mean(axis=(2, 3))
    xy = _take(surface, EARLY)
    dist = 1000. * np.linalg.norm(xy[:, -1] - xy[:, 0], axis=1, keepdims=True)
    return dict(pixels=coarse.reshape(len(x), -1), motion=delta.reshape(len(x), -1), depth=dist)


def _extract(root, meta, net, info):
    import numpy as np
    from .encoder import features, profile

    split = meta["split"]
    with np.load(root / f"{split}.npz", allow_pickle=False) as data:
        rgb, xy = data["rgb"], data["surface"]
    n = len(meta["rows"])
    check(rgb.shape == (n, len(TICKS), SIZE, SIZE, 3) and xy.shape == (n, len(TICKS), 2),
          "Invalid observation shape")
    for row, image, depth in zip(meta["rows"], rgb, xy):
        check(row["sensors"] == sha256(image.tobytes() + depth.tobytes()).hexdigest(),
              "Case and sensors are misaligned")
    if split == "train":
        info["latency"] = profile(net, _take(rgb[:1], EARLY))
    started = perf_counter()
    batch = info["batch"]
    parts = []
    for i in range(0, n, batch):
        x = rgb[i:i + batch]
        block = controls(x, xy[i:i + batch])
        for view, ticks in views(split == "test").items():
            block[view] = features(net, _take(x, ticks))
        parts.append(block)
        if len(parts) % 5 == 0 or i + batch >= n:
            print(f"{split} embeddings {min(i + batch, n)}/{n}", flush=True)
    info[split] = dict(extract_s=perf_counter() - started, clips=n * len(views(split == "test")))
    arrays = {k: np.concatenate([block[k] for block in parts]) for k in parts[0]}
    with (root / f"{split}-features.npz").open("xb") as f:
        np.savez(f, **arrays)
    return arrays


def labels(rows):
    return [float(not r["outcomes"]["reuse"]["ok"]) for r in rows]


def fit_view(train, y, validation, yv):
    """Solve ridge on CUDA with an unpenalized intercept, using train statistics only."""
    import torch

    x, y, val, yv = [torch.as_tensor(a, device="cuda", dtype=torch.float64)
                     for a in (train, y, validation, yv)]
    mu, base = x.mean(0), y.mean()
    x = x - mu
    scale = x.square().sum(1).mean().sqrt()
    check(bool(scale > 0), "Constant training features")
    x = x / scale
    dual = x.shape[0] < x.shape[1]
    gram = x @ x.T if dual else x.T @ x
    eye = torch.eye(len(gram), device=x.device, dtype=x.dtype)
    target = y - base if dual else x.T @ (y - base)
    trials, weights = [], []
    for ridge in RIDGES:
        coef = torch.linalg.solve(gram + ridge * eye, target)
        w = (x.T @ coef if dual else coef) / scale
        bias = base - mu @ w
        loss = ((val @ w + bias).clip(0, 1) - yv).square().mean()
        trials.append(dict(ridge=ridge, validation_brier=float(loss)))
        weights.append(torch.cat((w, bias.view(1))))
    best = min(range(len(trials)), key=lambda i: (trials[i]["validation_brier"], -RIDGES[i]))
    return weights[best].cpu().numpy(), dict(**trials[best], candidates=trials, dimensions=x.shape[1])


def _fit(arrays, data):
    import numpy as np

    y, yv = (labels(meta["rows"]) for meta in data)
    weights, selection = {}, {}
    for view in VIEWS:
        weights[view], selection[view] = fit_view(arrays[0][view], y, arrays[1][view], yv)
    weights["prior"] = np.array([np.mean(y)])
    return weights, selection


def predict(arrays, weights):
    """Compute all scores without receiving any case metadata or outcomes."""
    import numpy as np

    scores = {}
    check(set(arrays) == {*VIEWS, REVERSED}, "Expected seven frozen test views")
    check(set(weights) == {*VIEWS, "prior"}, "Invalid probe inventory")
    for view, x in arrays.items():
        w = weights["video" if view == REVERSED else view]
        scores[view] = (x.astype(np.float64) @ w[:-1] + w[-1]).clip(0., 1.)
    scores["prior"] = np.full(len(scores["video"]), float(weights["prior"][0]))
    check(all(np.isfinite(s).all() for s in scores.values()), "Non-finite scores")
    return scores


def _bind(rows, scores):
    return [dict(start=row["start"], sensors=row["sensors"],
                 scores={k: float(v[i]) for k, v in scores.items()},
                 actions={k: "inspect" if v[i] >= .5 else "reuse" for k, v in scores.items()})
            for i, row in enumerate(rows)]


def _artifact(root, meta):
    return dict(metadata=digest(meta), features=file_hash(root / (meta["split"] + "-features.npz")))


def verify_fit(root):
    freeze = read(root / "freeze.json")
    train = [verify_data(root, s) for s in ("train", "validation")]
    verify_groups(train)
    check(freeze["protocol"] == digest(protocol(root)) and freeze["sources"] == _sources(),
          "Changed design, feature or probe code")
    check(freeze["data"] == [_artifact(root, meta) for meta in train]
          and freeze["weights"] == file_hash(root / "heads.npz"), "Changed training evidence")
    return freeze


def _load(path):
    import numpy as np

    with np.load(path, allow_pickle=False) as data:
        return {k: data[k] for k in data.files}


def verify_predictions(root):
    """CPU-only verification recomputes scores and thresholded actions from stored features."""
    import numpy as np

    freeze = verify_fit(root)
    test = verify_data(root, "test")
    verify_groups([verify_data(root, s) for s in ("train", "validation")] + [test])
    decisions = read(root / "predictions.json")
    check(decisions["freeze"] == test["freeze"] == digest(freeze), "Test used a different fit")
    check(decisions["data"] == _artifact(root, test), "Test evidence mismatch")
    scores = predict(_load(root / "test-features.npz"), _load(root / "heads.npz"))
    replay = _bind(test["rows"], scores)
    check(len(replay) == len(decisions["rows"]), "Missing predictions")
    for saved, expected in zip(decisions["rows"], replay):
        check(saved.keys() == expected.keys() and saved["scores"].keys() == scores.keys()
              and all(saved[k] == expected[k] for k in ("start", "sensors", "actions"))
              and all(np.isclose(saved["scores"][k], expected["scores"][k], atol=1e-10, rtol=0)
                      for k in scores), "Frozen prediction does not reproduce")
    return decisions


def run(root, step, source, checkpoint, batch):
    import numpy as np
    from .encoder import encoder

    spec = protocol(root)
    train = [verify_data(root, s) for s in ("train", "validation")]
    if step == "fit":
        check(not (root / "test.json").exists(), "Test already collected")
        data = train
        freeze = None
    else:
        freeze = verify_fit(root)
        data = [verify_data(root, "test")]
        check(data[0]["freeze"] == digest(freeze), "Training changed since test collection")
        check(not (root / "outcomes.json").exists(), "Test has already been evaluated")
    verify_groups(train + (data if freeze else []))
    destination = root / ("predictions.json" if freeze else "freeze.json")
    check(not destination.exists(), "Choose a new output directory")
    t = perf_counter()
    with encoder(source, checkpoint, batch) as (net, info):
        if freeze:
            for k in ("revision", "source_files", "checkpoint", "versions", "dtype", "batch"):
                check(info[k] == freeze["runtime"][k], f"Test encoder changed {k}")
        arrays = [_extract(root, meta, net, info) for meta in data]
        if freeze:
            scores = predict(arrays[0], _load(root / "heads.npz"))
            rows = _bind(data[0]["rows"], scores)
            record = dict(freeze=digest(freeze), data=_artifact(root, data[0]), rows=rows)
        else:
            weights, selection = _fit(arrays, data)
            with (root / "heads.npz").open("xb") as f:
                np.savez(f, **weights)
            record = dict(protocol=digest(spec), sources=_sources(), selection=selection,
                          weights=file_hash(root / "heads.npz"), data=[_artifact(root, m) for m in data])
    record.update(runtime=info, seconds=perf_counter() - t)
    write(destination, record)
    return dict(step=step, sha256=digest(record), seconds=record["seconds"], runtime=info)
