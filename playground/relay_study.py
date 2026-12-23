"""Compare station acknowledgement, racing, in-gate handoff and a transferred freshness rule."""
from __future__ import annotations
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from statistics import mean,median
import argparse
import json
from pathlib import Path

from .common import ASSETS,POLICIES,HERE
from .readiness import FILE,checkpoint
from .relay import Relay,TASKS,DELAYS
from .timeline import Snapshot

MODES=("rush","auto","sync","source")
SEEDS=range(9600,9640)
FILE_OUT=ASSETS/"relay-study.json"


def stamp():
    paths=[HERE/(k+".py") for k in ("relay","relay_rig","relay_study","readiness","locomotion",
                                        "quadruped","legs","common","timeline")]
    return {p.name:sha256(p.read_bytes()).hexdigest() for p in paths+[FILE,POLICIES/"go2.npz",POLICIES/"g1.npz"]}


def trial(job):
    task,seed,mode=job
    w=Relay(seed,mode,task)
    origin=Snapshot(w)
    initial=sha256(origin.state.tobytes()+origin.bias.tobytes()).hexdigest()
    start=sha256()
    prefix=sha256()
    peak=0.
    while not w.terminal:
        w.advance()
        peak=max(w.pressure,peak)
        if w.frame<=36:start.update(w.d.qpos.tobytes())
        if w.received is None:prefix.update(w.d.qpos.tobytes())
    return dict(task=task,seed=seed,mode=mode,ok=w.terminal=="success",time=round(w.clock,2),
               signal=w.delay,seen=w.detected,received=w.received,age=w.message_age,passage=w.passed,
               wait=w.rejected,go=w.synchronized,plate=w.ever,held=w.beam_frames,
               attempts=w.attempts,repress=w.restored,force=round(peak,2),hits=w.hits,
               button=w.latch,travel=round(1000*w.button_max,2),fall=w.fallen,
               initial=initial,start=start.hexdigest(),prefix=prefix.hexdigest(),result=w.headline)


def summary(rows):
    result={}
    origins={}
    for row in rows:
        seed=row["seed"]
        task=row["task"]
        mode=row["mode"]
        assert mode in MODES and task in TASKS and seed in SEEDS
        pair=seed,task
        proof=row["initial"],row["start"]
        if origins.setdefault(pair,proof)!=proof:raise ValueError("different initial states")
        if mode!="rush":
            if origins.setdefault((seed,task,"signals"),row["prefix"])!=row["prefix"]:
                raise ValueError("feedback differs before reception")
        if row["age"] is not None:
            assert row["age"]==row["received"]-row["seen"]==row["signal"]
            if mode=="source":assert row["wait"]==(row["age"]>=checkpoint()["source"]["threshold"])
        if row["ok"]:
            assert row["button"] and row["plate"] and row["passage"] and not row["hits"] and not row["fall"]
            assert row["travel"]>=9.
    for task in TASKS:
        for mode in MODES:
            group=[r for r in rows if r["task"]==task and r["mode"]==mode]
            assert len(group)==len(SEEDS) and {r["seed"] for r in group}==set(SEEDS)
            times=[r["time"] for r in group if r["ok"]]
            def count(name):return sum(bool(r[name]) for r in group)
            result[task+"/"+mode]=dict(n=len(group),ok=len(times),collisions=count("hits"),falls=count("fall"),
                   ack=count("button"),restep=count("repress"),retry=sum(r["attempts"]>1 for r in group),
                   go=count("go"),wait=count("wait"),mean=round(mean(times),2) if times else None,
                   median=round(median(times),2) if times else None,
                   failed=[r["seed"] for r in group if not r["ok"]])
    return result


def main():
    a=argparse.ArgumentParser()
    a.add_argument("--workers",type=int,default=6)
    args=a.parse_args()
    source=stamp()
    jobs=[(task,i,mode) for task in TASKS for i in SEEDS for mode in MODES]
    rows=[]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for i,result in enumerate(pool.map(trial,jobs),1):
            rows.append(result)
            if i%40==0:print(i,len(jobs),flush=True)
    assert stamp()==source
    counts=summary(rows)
    for name,r in counts.items():print(name,r["ok"],r["collisions"],r["falls"],r["mean"],r["wait"])
    tmp=FILE_OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps(dict(source=source,rows=rows,counts=counts,delays=DELAYS,
                                  threshold=checkpoint()["source"]["threshold"]),allow_nan=False,separators=(",",":")))
    tmp.replace(FILE_OUT)


if __name__=="__main__":main()
