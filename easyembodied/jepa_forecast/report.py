"""Endpoint error in millimetres. Each reset stays intact in paired resampling."""
from __future__ import annotations

from ..jepa_study.design import DEVELOPMENT, HELD_OUT, check, digest, file_hash, read, write
from ..jepa_study.report import paired_interval
from .model import END, METHODS, _load, frozen
from .sensors import verified


def score(rows, targets, predictions, bootstrap=None):
    import numpy as np

    n = len(rows)
    check(set(predictions) == set(METHODS) and targets.shape == (n, 2)
          and all(v.shape == targets.shape for v in predictions.values()), "Invalid displacement panel")
    families = [r["family"] for r in rows]
    errors = {name: np.linalg.norm(value - targets, axis=1) for name, value in predictions.items()}
    stats, contrasts = {}, {}
    for name, distance in errors.items():
        check(np.isfinite(distance).all(), "Invalid endpoint error")
        item = dict(mean_mm=float(distance.mean()), median_mm=float(np.median(distance)),
                    p95_mm=float(np.percentile(distance, 95)))
        if bootstrap:
            item["ci95_mm"] = paired_interval(families, distance, bootstrap)["ci95"]
            if name != "video":
                comparisons = errors["video"] - distance
                contrasts[name] = dict(**paired_interval(families, comparisons, bootstrap),
                                       lower=int((comparisons < 0).sum()), higher=int((comparisons > 0).sum()))
        stats[name] = item
    return dict(n=n, layouts=len(set(families)), methods=stats, video_minus_mm=contrasts)


def hard_cases(rows, target, predictions, count=4):
    import numpy as np

    distance = np.linalg.norm(predictions["video"] - target, axis=1)
    order = np.argsort(-distance, kind="stable")
    cases, seen = [], set()
    for i in order:
        row = rows[i]
        if row["family"] in seen:
            continue
        seen.add(row["family"])
        cases.append(dict(seed=row["seed"], force_N=row["force_N"], target_mm=target[i].tolist(),
                          video_mm=predictions["video"][i].tolist(), error_mm=float(distance[i]),
                          pixels_error_mm=float(np.linalg.norm(predictions["pixels"][i] - target[i]))))
        if len(cases) == count:
            break
    return cases


def results(ref, out):
    import numpy as np

    seal = frozen(ref, out, refit=True)
    meta, at60, predictions, record = verified(ref, out)
    protocol = read(out / "protocol.json")
    bootstrap = protocol["bootstrap"]
    rows = meta["rows"]
    ticket = dict(predictions=digest(record), n=len(rows), tick=END)
    measured = read(out / "future.json")
    check(read(out / "measure-start.json") == ticket and all(measured[k] == v for k, v in ticket.items())
          and measured["future"] == file_hash(out / "future.npz"), "Forecasts and future targets do not match")
    future = _load(out / "future.npz")["surface"]
    check(future.shape == at60.shape and np.isfinite(future).all(), "Missing future cup surface")
    target = 1000 * (future.astype(np.float64) - at60.astype(np.float64))
    overall = score(rows, target, predictions, bootstrap)

    def subset(forces, intervals=False):
        idx = [i for i, r in enumerate(rows) if r["force_N"] in forces]
        return score([rows[i] for i in idx], target[idx], {k: v[idx] for k, v in predictions.items()},
                     bootstrap if intervals else None)

    return dict(schema=1, author="ZZH", simulation_only=True, protocol=protocol,
                training=read(out / "freeze.json")["selection"], encoder=record["encoder"],
                seconds=dict(observe=meta["seconds"], predict=record["seconds"], measure=measured["seconds"]),
                evidence=dict(freeze=seal, test=digest(meta), forecasts=digest(record), measurement=digest(measured)),
                all=overall, primary=overall["video_minus_mm"]["pixels"],
                unseen_force=subset(set(HELD_OUT) - set(DEVELOPMENT), True),
                by_force={str(f): subset({f}) for f in HELD_OUT}, hardest=hard_cases(rows, target, predictions))


def report(ref, out, verify=False):
    from .card import card

    data = results(ref, out)
    for name, payload in (("summary.json", data), ("card.json", card(data))):
        if verify:
            check(read(out / name) == payload, "Mismatch in " + name)
        else:
            write(out / name, payload)
    return dict(verified=verify, cases=data["all"]["n"], primary=data["primary"],
                sha256=file_hash(out / "summary.json"))
