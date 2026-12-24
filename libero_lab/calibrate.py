"""Fit per-task, per-renderer detectors on nominal trajectories with an independent calibration split."""
import argparse
import hashlib
import json
import os
import re
import time

import numpy as np

from libero_lab.monitor import Predictor, feature, robot
from paths import DATA, EPISODES


def read_runs(tag, task, preview):
    valid = {}
    seen = set()
    for path in sorted(EPISODES.glob("20*/meta.json")):
        info = json.loads(path.read_text())
        if info.get("tag") != tag or (info["task"], info["fast_preview"]) != (task, preview):
            continue
        if (info.get("monitor") != "observe" or info["policy"] != "pi05-jepa" or
                info["branch"] != "live" or info["fault"]["kind"] != "none" or info["intervention"]):
            raise ValueError(f"Non-nominal input {info['id']}. Use a separate label for calibration runs.")
        if info["seed"] in seen:
            raise ValueError(f"Duplicate initial state {info['seed']} for {tag}. Use distinct calibration labels.")
        seen.add(info["seed"])
        if not info["success"]:
            continue
        with np.load(path.with_name("features.npz"), allow_pickle=False) as data:
            run = {k: data[k].astype(np.float64) for k in data.files}
        if len(run["t"]) < 9 or not np.all(np.diff(run["t"]) == 5) or np.any(run["segment"]):
            raise ValueError(f"Invalid nominal rollout {info['id']}")
        rows = [json.loads(line) for line in path.with_name("trace.jsonl").read_text().splitlines()]
        # Select exactly one copy of every matured signal, not repeated UI frames.
        run["long"] = [r["signals"] for r in rows if r.get("signals", {}).get("due") == r["step"]]
        run.update(id=info["id"], seed=info["seed"])
        valid[info["seed"]] = run
    return [valid[k] for k in sorted(valid)]


def training_data(model, runs):
    xs, ys = [], []
    for run in runs:
        codes = model.project(run["z"], run["q"])
        states = np.stack([robot(s) for s in run["state"]])
        for i in range(len(codes)-1):
            xs.append(model.features(codes[max(0, i-2):i+1], states[i], run["actions"][i]))
            ys.append(np.concatenate([codes[i+1]-codes[i], states[i+1]-states[i]]))
    return np.stack(xs), np.stack(ys)


def ridge(x, y, reg):
    mean = x.mean(axis=0)
    scale = np.maximum(x.std(axis=0), 1e-4)
    u = (x-mean)/scale
    baseline = y.mean(axis=0)
    w = np.linalg.solve(u.T@u + reg*np.eye(u.shape[1]), u.T @ (y-baseline))
    return dict(x_mean=mean, x_std=scale, weights=w, y_mean=baseline)


def fit(training, validation, rank=16, reg=20.):
    features = np.vstack([feature(run["z"], run["q"]) for run in training])
    center = features.mean(axis=0)
    _, s, vectors = np.linalg.svd(features-center, full_matrices=False)
    k = min(rank, int((s > 1e-8).sum()))
    if k < 2:
        raise ValueError("No visual variation in the training features")
    basis, scale = vectors[:k].T, s[:k]/np.sqrt(len(features))
    model = Predictor(dict(center=center, basis=basis, scale=scale))
    x, y = training_data(model, training)
    model.arrays.update(ridge(x, y, reg))
    residuals = {k: [] for k in ("e5", "motion", "grip", "e31", "p90")}
    for run in validation:
        codes = model.project(run["z"], run["q"])
        states = [robot(s) for s in run["state"]]
        for i in range(len(codes)-1):
            guess = model.predict(codes[max(0, i-2):i+1], states[i], run["actions"][i])
            errors, _ = model.measure(guess, codes[i+1], states[i+1])
            for name, value in errors.items():
                residuals[name].append(value)
        for signals in run["long"]:
            if signals["issued"] + 31 != signals["due"]:
                raise ValueError("Invalid pair offset")
            for name in ("e31", "p90"):
                residuals[name].append(signals[name])
    # The operating point is frozen before any disturbed run. The sample maximum
    # protects against repeatedly alerting on the natural transitions in this small set.
    limits = {}
    summary = {}
    for name, values in residuals.items():
        if len(values) < 10 or not np.isfinite(values).all():
            raise ValueError(f"Insufficient calibration data for {name}")
        limits[name] = max(1e-6, float(max(values))*1.025)
        summary[name] = dict(n=len(values), median=float(np.median(values)), max=float(max(values)))
    # Diagnostics only. The online predictor always receives the actual proposed block.
    vx, vy = training_data(model, validation)
    no_action = ridge(x[:, :-35], y, reg)
    shuffled = vx.copy()
    shuffled[:, -35:] = np.random.default_rng(42).permutation(vx[:, -35:])
    scores = {}
    for name, a, data in (("copy", None, vx), ("no_action", no_action, vx[:, :-35]),
                          ("shuffle", model.arrays, shuffled), ("action", model.arrays, vx)):
        pred = 0. if a is None else ((data-a["x_mean"])/a["x_std"])@a["weights"] + a["y_mean"]
        err = pred-vy
        scores[name] = dict(latent_rmse=float(np.sqrt(np.mean(err[:, :-4]**2))),
                            xyz_mm=float(1000*np.linalg.norm(err[:, -4:-1], axis=1).mean()))
    metrics = dict(limits=limits, residuals=summary, ablation=scores,
                   rank=k, ridge=reg, train_transitions=len(x), validation_transitions=len(vx),
                   explained_variance=float((s[:k]**2).sum()/(s**2).sum()))
    return model.arrays, metrics


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--tag", required=True)
    p.add_argument("--task", type=int, choices=range(10), default=5)
    p.add_argument("--preview", action="store_true")
    p.add_argument("--name", help="Default is spatial-tN or spatial-tN-preview")
    p.add_argument("--train", type=int, default=8, help="Number of successful fit seeds in ascending order")
    p.add_argument("--replace", action="store_true", help="Allow updating an existing named calibration")
    args = p.parse_args()
    name = args.name or f"spatial-t{args.task}" + ("-preview" if args.preview else "")
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,72}", name):
        p.error("Invalid calibration name")
    base = DATA/"calibrations"
    base.mkdir(parents=True, exist_ok=True)
    path = base/f"{name}.npz"
    if path.exists() and not args.replace:
        p.error("Calibration exists. Choose another name, or pass --replace")
    task = f"libero_spatial_t{args.task}"
    runs = read_runs(args.tag, task, args.preview)
    if args.train < 3 or len(runs) < args.train + 2:
        p.error(f"Found {len(runs)} successful episodes. Need at least 3 training and 2 calibration seeds")
    train, validation = runs[:args.train], runs[args.train:]
    arrays, metrics = fit(train, validation)
    meta = dict(name=name, task=task, policy="pi05-jepa", fast_preview=args.preview,
                tag=args.tag, seeds=[r["seed"] for r in runs],
                train=[r["id"] for r in train], validation=[r["id"] for r in validation], **metrics)
    digest = hashlib.sha256(json.dumps(meta, sort_keys=True, allow_nan=False).encode())
    for tensor in arrays.values():
        digest.update(np.ascontiguousarray(tensor).tobytes())
    meta.update(id=digest.hexdigest(), created_at=time.time())
    text = json.dumps(meta, indent=2, allow_nan=False)
    # Preserve exact parameters by content ID when the named default is updated.
    saved = base/(meta["id"]+".npz")
    tmp = base/f".{name}-{os.getpid()}.npz"
    np.savez_compressed(tmp, metadata=text, **arrays)
    tmp.replace(saved)
    temp_link = tmp.with_suffix(".link")
    temp_link.symlink_to(saved.name)
    temp_link.replace(path)
    path.with_suffix(".json").write_text(text)
    print(text, flush=True)


if __name__ == "__main__":
    main()
