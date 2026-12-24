"""Portable CPU predictor. Only the pre-choice Cup interface may reach the MLP."""
from math import exp, isfinite
from pathlib import Path
from time import perf_counter_ns

from ..config import require
from ..records import digest
from .study import COST, VIEWS, file_hash, manifest, read


def _get(obj, field):
    return obj[field] if isinstance(obj, dict) else getattr(obj, field)


def _finite(x):
    return type(x) in (int, float) and isfinite(x)


SURFACE = ("displacement_mm", "dx_mm", "dy_mm", "abs_y_error_mm", "x_error_mm",
           "last_dy_mm", "first_pixels", "last_pixels")
FIELDS = dict(depth=["displacement_mm"], jepa=["ratio"], pair=["displacement_mm", "ratio"],
              surface=list(SURFACE), joint=[*SURFACE, "ratio"])
DIMS = (32, 16, 6)


def features(obs, view):
    """Features have no episode identity, true pose, future outcome or fault metadata."""
    require(view in VIEWS, "Unknown intervention view")
    x = []
    if view != "jepa":
        distance = _get(obs, "displacement_mm")
        require(_finite(distance) and distance >= 0, "Needs a valid depth displacement")
        x.append(distance)
    if view in ("surface", "joint"):
        history = _get(obs, "history")
        ticks = [_get(s, "tick") for s in history]
        require(ticks == list(range(54, 73)), "Expected 19 observations ending at frame 72")
        start, recent, last = [_get(history[i], "cup_surface_m") for i in (0, -5, -1)]
        target = _get(obs, "estimated_mm")
        require(all(p is not None and len(p) == 3 and all(_finite(v) for v in p)
                    for p in (start, recent, last, target)), "Needs visible surfaces and wrist estimate")
        x.extend((1000 * (last[0] - start[0]), 1000 * (last[1] - start[1]),
                  abs(last[1] * 1000 - target[1]), last[0] * 1000 - target[0],
                  1000 * (last[1] - recent[1]), _get(history[0], "pixels"), _get(history[-1], "pixels")))
        require(all(_finite(v) for v in x) and min(x[-2:]) > 0, "No visible cup pixels")
    if view in ("jepa", "pair", "joint"):
        peak = _get(obs, "ratio")
        require(_finite(peak) and peak >= 0, "Needs the uncensored State-JEPA ratio")
        x.append(peak)
    return x


def _forward(model, x):
    z = [(v - center) / scale for v, center, scale in zip(x, model["mean"], model["scale"], strict=True)]
    for i, layer in enumerate(model["layers"]):
        z = [b + sum(a * w for a, w in zip(z, row, strict=True))
             for b, row in zip(layer["bias"], layer["weight"], strict=True)]
        if i < 2:
            z = [v / (1 + exp(-v)) if v >= 0 else v * exp(v) / (1 + exp(v)) for v in z]
    top = max(z[:3])
    probs = [exp(v - top) for v in z[:3]]
    rescue, harm = probs[1] / sum(probs), probs[2] / sum(probs)
    seconds, realigns, violations = z[3] * COST["deadline_s"], z[4], z[5]
    delta = (rescue - harm + COST["second"] * seconds - COST["check"]
             - COST["realign"] * realigns - COST["violation"] * violations)
    return dict(action="inspect" if delta > 0 else "reuse", delta=delta, rescue=rescue, harm=harm,
                seconds=seconds, realigns=realigns, violations=violations)


def predict(model, obs):
    """Estimate inspect minus reuse, before any optional model-call fee."""
    return _forward(model, features(obs, model["view"]))


def load_model(path):
    """Read a JSON checkpoint with integrity, shape and known-answer checks."""
    model = read(path)
    expected = model.pop("sha256")
    require(digest(model) == expected, "Intervention model hash mismatch")
    view = model["view"]
    require(model["schema"] == 1 and view in VIEWS and model["fields"] == FIELDS[view]
            and model["cost"] == COST, "Unsupported feature or utility version")
    dim = len(model["fields"])
    require(len(model["mean"]) == len(model["scale"]) == dim
            and all(_finite(v) for v in model["mean"])
            and all(_finite(v) and v > 0 for v in model["scale"]), "Invalid normalization")
    for n, layer in zip(DIMS, model["layers"], strict=True):
        weights = layer["weight"]
        require(len(weights) == len(layer["bias"]) == n and all(
            len(row) == dim and all(_finite(v) for v in row) for row in weights)
            and all(_finite(v) for v in layer["bias"]), "Invalid predictor shape or weights")
        dim = n
    probe = model["probe"]
    require(abs(_forward(model, probe["x"])["delta"] - probe["delta"]) < 1e-5,
            "Intervention export failed parity check")
    return dict(model, sha256=expected)


def verify_fit(root):
    spec = manifest(root)
    fit = root / "fit"
    locks = read(fit / "freeze.json")
    require(locks["manifest"] == digest(spec), "Mismatched protocol")
    for k in ("train", "validation"):
        require(locks["data"][k] == file_hash(root / f"{k}.jsonl"), f"Changed {k} data")
    seeds = spec["plan"]["fit_seeds"]
    names = {f"{v}-{s}" for v in VIEWS for s in seeds} | set(VIEWS)
    require(names == set(locks["models"]), "Incomplete model inventory")
    for name, wanted in locks["models"].items():
        require(file_hash(fit / f"{name}.json") == wanted, "Frozen model changed")
    return locks


def baseline(obs):
    """Four fixed policies using the same observations at the same opportunity."""
    return dict(reuse="reuse", inspect="inspect",
                visual="inspect" if features(obs, "depth")[0] > 8 else "reuse",
                threshold="inspect" if features(obs, "jepa")[0] > 1 else "reuse")


def thresholds(obs, cuts):
    return {f"cut_{key}": ("inspect" if features(obs, key)[0] > cut else "reuse")
            for key, cut in cuts.items()}


def frozen_policy(fit):
    """Make all test decisions inside the pre-fork callback. Timings are measurements only."""
    fit = Path(fit)
    lock = verify_fit(fit.parent)
    models = {k: load_model(fit / (k + ".json")) for k in lock["models"]}

    def decide(obs):
        fixed = {**baseline(obs), **thresholds(obs, lock["cuts"])}
        results = {k: dict(action=v) for k, v in fixed.items()}
        for name, mdl in models.items():
            start = perf_counter_ns()
            results[name] = predict(mdl, obs)
            results[name]["ms"] = (perf_counter_ns() - start) / 1e6
        return results

    return decide
