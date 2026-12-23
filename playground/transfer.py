"""Age-based navigation transfer. Compare actual paired turn / turn-and-recheck outcomes.

The selector observes no simulator label, no scene ID and no joint coordinates. At each
decision, only the timestamp of the most recent valid range sample survives. We fit
a discrete one-split policy on the source domain and transfer without fitting on G1.
"""
from __future__ import annotations
import argparse
from collections import defaultdict
from hashlib import sha256
import json
import multiprocessing as mp
import time

import numpy as np
from .catalog import create
from .common import ASSETS, DT, HERE, ROOT
from .evaluate import save, default, digest
from .predict import attach
from .readiness import FIRST, EXTRA, MISSING, FILE
from .timeline import Snapshot

STORE=ROOT/"qa"/"transfer"
GROUPS={
    "source":("go2","late",3000,256),
    "target":("g1","late",4000,256),
    "within":("go2","late",6000,128),
    "novel":("go2","far",6500,128),
    "test":("g1","far",7000,256)
}
CUTS=range(MISSING+2)
BUDGETS=[8,32,128]
SESSIONS=20


def utility(x):
    """100 points for success, -15 for collision, -60 for falling and -2 per second."""
    return 100*x["ok"]-15*int(x["hits"]>0)-60*x["fall"]-2*x["time"]


def finish(w):
    while not w.terminal:w.advance()
    v=dict(ok=int(w.terminal=="success"),hits=w.hits,fall=int(w.fallen),time=round(w.clock,2),
           decision=w.decision,reading=w.view.get(1),age=w.probe_age,wait=int(w.resampled),
           frame=w.picked,arrival=w.reached,press=w.pressed)
    v["reward"]=round(utility(v),4)
    return v


def run(job):
    group,scene,layout,seed=job
    w=attach(create(scene,seed,"auto",layout))
    while w.scan_start is None or w.frame-w.scan_start<FIRST:
        if w.terminal or w.frame>180:raise ValueError(job)
        w.advance()
    branch=Snapshot(w)
    sig=sha256(branch.state.tobytes()).hexdigest()
    a,b=branch.restore(),branch.restore()
    b.mode="double"
    first=finish(a)
    second=finish(b)
    if first["age"]!=second["age"] or second["frame"]-first["frame"]!=EXTRA:
        raise RuntimeError((job,first,second))
    if seed%32==0:
        if first!=finish(w) or not np.array_equal(a.d.qpos,w.d.qpos):
            raise RuntimeError(("branch discrepancy",job))
    return dict(group=group,scene=scene,seed=seed,layout=layout,age=first["age"],
                head=sig,gate=round(w.gate_x,6),take=first,wait=second)


def compute(jobs,workers):
    for k in ("g1","go2"):create(k)
    rows=[]
    start=time.monotonic()
    with mp.get_context("fork").Pool(workers) as pool,(STORE/"running.jsonl").open("w") as fp:
        for i,r in enumerate(pool.imap_unordered(run,jobs,chunksize=2),1):
            fp.write(json.dumps(r,default=default)+"\n")
            rows.append(r)
            if i%48==0 or i==len(jobs):
                fp.flush()
                print(f"paired {i:4}/{len(jobs)} {r['group']}  {time.monotonic()-start:.1f} s",flush=True)
    return sorted(rows,key=lambda r:(r["group"],r["seed"]))


def fit(rows,prior=None):
    # The total advantage as a function of cutoff can be computed with one suffix sum.
    gains=np.zeros(len(CUTS),float)
    for r in rows:gains[r["age"]]+=r["wait"]["reward"]-r["take"]["reward"]
    scores=gains[::-1].cumsum()[::-1]
    if prior is not None:
        # One source model is available, not any of the source observations.
        scores-=np.minimum(np.abs(np.arange(len(scores))-prior),15)*1.75
    # Equal empirical reward breaks towards the higher threshold (fewer extra checks).
    return int(len(scores)-1-np.argmax(scores[::-1]))


def evaluate(rows,threshold):
    checked=[int(r["age"]>=threshold) for r in rows]
    selected=[r["wait"] if wait else r["take"] for r,wait in zip(rows,checked)]
    stats=dict(n=len(rows),ok=sum(v["ok"] for v in selected),extra=sum(checked),hits=sum(v["hits"] for v in selected),
               falls=sum(v["fall"] for v in selected),time=round(float(np.mean([v["time"] for v in selected])),3),
               mean_reward=round(float(np.mean([v["reward"] for v in selected])),3),threshold=threshold,
               save=sum(x["ok"]>r["take"]["ok"] for x,r in zip(selected,rows)),
               harm=sum(x["ok"]<r["take"]["ok"] for x,r in zip(selected,rows)))
    return stats


def mean_summary(samples):
    return {key:round(float(np.mean([r[key] for r in samples])),3)
            for key in ("ok","hits","extra","time","falls","mean_reward","threshold")}


def analyse(records):
    sets=defaultdict(list)
    for r in records:sets[r["group"]].append(r)
    source,target,test=sets["source"],sets["target"],sets["test"]
    src=fit(source)
    dst=fit(target[:128])
    choices={"take":MISSING+1,"always":0,"guard":5,"source":src,"target":dst}
    batch={group:{m:evaluate(sets[group],thr) for m,thr in choices.items()} for group in ("within","novel","test")}
    curves=[]
    for n in BUDGETS:
        outputs=defaultdict(list)
        for i in range(SESSIONS):
            gen=np.random.default_rng(42420+i)
            s=[source[j] for j in gen.permutation(len(source))[:n]]
            t=[target[j] for j in gen.permutation(len(target))[:n]]
            modes={"frozen":src,"scratch":fit(t),"adapt":fit(t,prior=src),
                   "joint":fit(s[:n//2]+t[:n//2]),"pool":fit(source+t)}
            for m,v in modes.items():outputs[m].append(evaluate(test,v))
        curve={m:mean_summary(rows) for m,rows in outputs.items()}
        for m in ("adapt","frozen","joint","pool"):
            curve[m]["negative"]=sum(a["mean_reward"]<b["mean_reward"] for a,b in zip(outputs[m],outputs["scratch"]))
        curves.append(dict(n=n,results=curve))
    examples=[]
    for row in test:
        if row["take"]["ok"]<row["wait"]["ok"] and row["age"]>=src:
            examples.append(row["seed"])
    manifest=dict(feature="age_frames",version=1,dt=DT,extra=EXTRA,scan=FIRST,groups=GROUPS,
                  policies={"source":{"threshold":src,"n":len(source),"body":"go2"},
                            "target":{"threshold":dst,"n":128,"body":"g1"}},
                  hashes={k:digest(HERE/(k+".py")) for k in ("legs","transfer","readiness","locomotion","quadruped")},
                  family="single-threshold",fit="100 success - 15 any_collision - 60 fall - 2 * seconds")
    report=dict(**manifest,experiments=batch,curves=curves,sessions=SESSIONS,examples=examples[:5],
                records_sha=digest(STORE/"pairs.json"),pairs=len(records))
    return manifest,report


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--workers",default=7,type=int)
    p.add_argument("--analyse",action="store_true")
    p.add_argument("--publish",action="store_true")
    args=p.parse_args()
    STORE.mkdir(exist_ok=True,parents=True)
    if args.analyse:
        records=json.loads((STORE/"pairs.json").read_text())
        if args.publish:p.error("publishing requires a fresh simulation run")
    else:
        if not 1<=args.workers<=24:raise ValueError("invalid worker count")
        jobs=[(g,k,c,seed) for g,(k,c,start,n) in GROUPS.items() for seed in range(start,start+n)]
        records=compute(jobs,args.workers)
        save(STORE/"pairs.json",records)
    spec,report=analyse(records)
    save(STORE/"checkpoint.json",spec)
    save(STORE/"result.json",report)
    if args.publish:
        save(FILE,spec)
        save(ASSETS/"transfer-pairs.json",records)
        save(ASSETS/"transfer.json",report)
    print("Thresholds",spec["policies"])
    for k,row in report["experiments"]["test"].items():print(k,row)
    for row in report["curves"]:print(row["n"],{k:s["mean_reward"] for k,s in row["results"].items()})
    print("Examples",report["examples"])

if __name__=="__main__":main()
