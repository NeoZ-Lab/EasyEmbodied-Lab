"""Fit on drawer-only snapshots and freeze before testing the other mechanisms."""
from __future__ import annotations

import argparse
from hashlib import sha256
import multiprocessing as mp
import time

import numpy as np
from .common import ASSETS, HERE, ROOT
from .evaluate import save, digest
from .predict import attach
from .strokes import StrokeTrial, POLICIES, decide
from .timeline import Snapshot

GROUPS = {"source":("drawer",2000), "drawer":("drawer",2400), "door":("door",4600), "switch":("switch",5600)}
COUNT = 256
CUTS = tuple(i / 200 for i in range(100, 241))
STORE = ROOT/"qa"/"strokes"


def finish(w):
    while not w.terminal:
        if w.frame > 450: raise RuntimeError("stroke stalled")
        w.advance()
    t = round(w.clock, 2)
    ok = int(w.terminal == "success")
    collateral = int(w.max_drift > .005)
    return dict(ok=ok, time=t, other_mm=round(w.max_drift*1000,5), collateral=collateral,
                attempts=w.attempts[w.part], score=round(100*ok-2*t-25*collateral, 2))


def run(job):
    group, seed = job
    part = GROUPS[group][0]
    w = attach(StrokeTrial(seed, part, "accept"))
    while not w.deciding:
        if w.terminal or w.frame > 145: raise RuntimeError(job)
        w.advance()
    snap = Snapshot(w)
    sig = sha256(snap.state.tobytes()+snap.bias.tobytes()).hexdigest()
    no = finish(snap.restore())
    redo = None
    if not w.interlock:
        alt = snap.restore()
        alt.gate = "repeat"
        redo = finish(alt)
        assert redo["attempts"] == 2
    item = dict(group=group, seed=seed, part=part, frame=snap.f, signature=sig, observation=w.observation,
                truth=w.stroke_samples[0]["physical"], travel=w.stroke_samples[0]["travel"],
                locked=w.interlock, disturbance=w.imposed_value, layout=w.layout, accept=no, retry=redo)
    assert no["attempts"] == 1
    if seed%16 == 0 and no != finish(w):
        raise RuntimeError("checkpoint mismatch")
    return item


def choose(row, name, thresholds):
    return bool(not row["locked"] and decide(name, row["observation"], thresholds))


def predict(row, name, thresholds):
    return row["retry" if choose(row, name, thresholds) else "accept"]


def fit(rows):
    if not rows or any(r["group"]!="source" or r["part"]!="drawer" for r in rows):
        raise ValueError("fit requires the source drawers only")
    out = {}
    for policy in ("relative", "stroke"):
        scores = [sum(round(100*predict(r, policy, {policy:c})["score"]) for r in rows) for c in CUTS]
        best = [c for c,v in zip(CUTS,scores) if v==max(scores)]
        out[policy] = best[(len(best)-1)//2]  # midpoint of the optimal set, lower tie
    return out


def report(rows, name, thresholds):
    n = len(rows)
    picks = [choose(r,name,thresholds) for r in rows]
    values = [predict(r,name,thresholds) for r in rows]
    return dict(n=n,ok=sum(v["ok"] for v in values), repeats=sum(picks),
                redundant=sum(int(p and r["accept"]["ok"]) for r,p in zip(rows,picks)),
                lost=sum(int(not p and r["retry"] is not None and
                             r["retry"]["ok"] and not r["accept"]["ok"]) for r,p in zip(rows,picks)),
                gains=sum(int(v["ok"]>r["accept"]["ok"]) for r,v in zip(rows,values)),
                harm=sum(int(v["ok"]<r["accept"]["ok"]) for r,v in zip(rows,values)),
                collateral=sum(v["collateral"] for v in values),
                mean_time=round(sum(v["time"] for v in values)/n,4),
                mean_score=round(sum(v["score"] for v in values)/n,4))


def describe(rows, thresholds):
    out = {}
    for group in GROUPS:
        selected = [r for r in rows if r["group"]==group]
        models = {name:report(selected,name,thresholds) for name in POLICIES}
        examples = dict(gain=[], redundant=[], missed=[], locked=[])
        for row in selected:
            a = predict(row,"contact",thresholds)
            b = predict(row,"stroke",thresholds)
            if row["locked"]: examples["locked"].append(row["seed"])
            if b["ok"]>a["ok"]: examples["gain"].append(row["seed"])
            if b["ok"] and not choose(row,"stroke",thresholds) and choose(row,"relative",thresholds):
                examples["redundant"].append(row["seed"])
            if not b["ok"] and not row["locked"]: examples["missed"].append(row["seed"])
        out[group] = dict(n=len(selected), interlocks=sum(r["locked"] for r in selected),
                          early=sum(r["observation"]["seen"] and not r["truth"] for r in selected),
                          policies=models, examples={k:v[:6] for k,v in examples.items()})
    return out


def code():
    files = ["arm","common","workbench","optic","stroke_study","strokes","timeline","predict","features"]
    return {name:digest(HERE/(name+".py")) for name in files}


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--publish", action="store_true")
    a=ap.parse_args()
    start=time.monotonic()
    start_hash=code()
    rows=[]
    STORE.mkdir(exist_ok=True, parents=True)
    with mp.get_context("spawn").Pool(max(1,min(12,a.workers))) as pool:
        for group, (_, seed) in GROUPS.items():
            jobs=[(group, i) for i in range(seed,seed+COUNT)]
            group_rows=pool.map(run,jobs,chunksize=4)
            if group=="source": thresholds=fit(group_rows)
            rows.extend(group_rows)
            print(group, thresholds, round(time.monotonic()-start,1), flush=True)
    assert start_hash==code()
    result=describe(rows,thresholds)
    for path in [STORE]+([ASSETS] if a.publish else []):
        records=path/"stroke-pairs.json"
        save(records,rows)
        save(path/"strokes.json",dict(schema=1,groups=GROUPS, n=len(rows),
              pairs=sum(not r["locked"] for r in rows),records_sha=digest(records),code=start_hash,
              coefficients=thresholds,results=result))
    print("finished",len(rows),"at",path)


if __name__ == "__main__":
    main()
