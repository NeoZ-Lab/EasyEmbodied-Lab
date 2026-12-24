"""Independent NumPy checks on the stored features, fit, decisions and paired outcomes."""
from __future__ import annotations

from hashlib import sha256
from math import isclose

from .design import (EARLY, MODEL_SHA, RIDGES, TICKS, VIEWS, check, digest, read,
                     verify_data, verify_groups)
from .encoder import RELEASE, UPSTREAM
from .probe import _load, controls, labels, verify_predictions


def _branch(row):
    check(set(row["outcomes"]) == {"reuse", "inspect"}, "Need both physical branches")
    for result in row["outcomes"].values():
        check(result["start"] == row["start"] and len(result["final"]) == 64
              and type(result["ok"]) is bool and 72 < result["end"] <= 1600
              and result["seconds"] == result["end"] / 25, "Invalid paired outcome")


def _inputs(root, split, rows, arrays):
    import numpy as np

    raw = _load(root / f"{split}.npz")
    n = len(rows)
    check(set(raw) == {"rgb", "surface"} and all(len(x) == n for x in raw.values()),
          "Unknown or missing observations")
    check(all(len(x) == n and np.isfinite(x).all() for x in arrays.values()), "Invalid features")
    for i, row in enumerate(rows):
        rgb, xy = raw["rgb"][i], raw["surface"][i]
        early = rgb[[TICKS.index(t) for t in EARLY]]
        check(sha256(rgb[0].tobytes()).hexdigest() == row["first_frame"]
              and sha256(early.tobytes()).hexdigest() == row["early_clip"]
              and sha256(rgb.tobytes() + xy.tobytes()).hexdigest() == row["sensors"],
              "Capture and sensor hashes disagree")
    for i in range(0, n, 8):
        batch = controls(raw["rgb"][i:i + 8], raw["surface"][i:i + 8])
        for key in batch:
            check(np.allclose(arrays[key][i:i + 8], batch[key], atol=1e-6, rtol=1e-6),
                  f"Changed {key} control features")


def _ridge_check(x, y, val, yv, w, selected):
    """Replay the GPU validation sweep with CPU linear algebra."""
    import numpy as np

    x = x.astype(np.float64)
    center = x.mean(0)
    x -= center
    scale = np.sqrt(np.mean((x * x).sum(1)))
    x /= scale
    dual = len(x) < x.shape[1]
    gram = x @ x.T if dual else x.T @ x
    target = y - y.mean() if dual else x.T @ (y - y.mean())
    trials = selected["candidates"]
    check([c["ridge"] for c in trials] == list(RIDGES) and selected["dimensions"] == x.shape[1],
          "Incorrect ridge grid or dimensions")
    best = min(trials, key=lambda item: (item["validation_brier"], -item["ridge"]))
    check(all(selected[k] == best[k] for k in best), "Selection differs from validation minimum")
    for trial in trials:
        alpha = np.linalg.solve(gram + trial["ridge"] * np.eye(len(gram)), target)
        coef = (x.T @ alpha if dual else alpha) / scale
        bias = y.mean() - center @ coef
        score = (val @ coef + bias).clip(0., 1.)
        check(isclose(float(np.mean((score - yv) ** 2)), trial["validation_brier"], abs_tol=1e-8),
              "Validation Brier does not reproduce")
        if trial == best:
            check(np.allclose(np.r_[coef, bias], w, atol=1e-6, rtol=1e-6),
                  "Weights do not reproduce from training features")


def audit_fit(root):
    import numpy as np
    from .probe import verify_fit

    freeze = verify_fit(root)
    weights = _load(root / "heads.npz")
    sets = [verify_data(root, s) for s in ("train", "validation")]
    arrays = [_load(root / (m["split"] + "-features.npz")) for m in sets]
    for split, x in zip(sets, arrays):
        check(set(x) == set(VIEWS), "Incorrect development views")
        for row in split["rows"]:
            _branch(row)
        _inputs(root, split["split"], split["rows"], x)
    y, yv = [np.array(labels(m["rows"])) for m in sets]
    check(weights["prior"].tolist() == [y.mean()], "Changed prior")
    for name in VIEWS:
        _ridge_check(arrays[0][name], y, arrays[1][name], yv, weights[name], freeze["selection"][name])
    return freeze


def audit(root):
    decisions = verify_predictions(root)
    freeze = audit_fit(root)
    for info in (freeze["runtime"], decisions["runtime"]):
        check(info["checkpoint"] == MODEL_SHA and info["source_files"] == UPSTREAM
              and info["revision"] == RELEASE and info["dtype"] == "bfloat16",
              "Unexpected encoder provenance")
    sets = [verify_data(root, key) for key in ("train", "validation", "test")]
    verify_groups(sets)
    prefix = sets[-1]["rows"]
    _inputs(root, "test", prefix, _load(root / "test-features.npz"))
    ticket, measured = read(root / "replay-start.json"), read(root / "outcomes.json")
    check(ticket == dict(predictions=digest(decisions), cases=len(prefix))
          and all(ticket[k] == measured[k] for k in ticket)
          and len(measured["rows"]) == len(prefix), "Outcome count or prediction digest mismatch")
    for original, row in zip(prefix, measured["rows"]):
        check({k: v for k, v in row.items() if k != "outcomes"} == original,
              "Measured outcomes differ from saved test prefix")
        _branch(row)
    return sets, freeze, decisions, measured
