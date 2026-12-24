"""Finish the other 60 development rows, keeping pilot observations and all holdouts separate.

Run in sim-venv. Freeze once before starting a worker. Independent processes can
own disjoint round-robin slices. Reopening a slice verifies every completed row.
The original protocol and per-case executor stay byte-identical to the pilot.
"""
from __future__ import annotations
import argparse
import csv
import fcntl
from hashlib import sha256
import json
from pathlib import Path
import random
from types import SimpleNamespace

import numpy as np

from . import development as dev
from paths import CODE,DATA
from libero_lab.suite import grasp_onset

EXTRA=DATA/"playground/study/dev60"
PLAN=EXTRA/"dev-plan.json"
DAMAGES={"clean":0,"slip_short":8,"slip_long":15}


def expand():
    pilot=dev.check_plan()
    prior={(r["task"],r["init"],r["condition"]):r for r in pilot["cases"]}
    tasks=(3,5,8)
    eligible={(t,i,k) for t in tasks for i in range(42,50) for k in DAMAGES}
    assert len(prior)==12 and set(prior)<=eligible
    predictors={t:dev.get_predictor(SimpleNamespace(**{**vars(dev.CFG),"task":t})) for t in tasks}
    rows=[]
    seen=set()
    with (DATA/"plans/v06-split-draft.csv").open() as f:
        for r in csv.DictReader(f):
            if r["split"]!="development":continue
            t=int(r["task"].split("_t")[-1])
            i=int(r["init"])
            condition=r["condition"]
            k=(t,i,condition)
            assert k in eligible and k not in seen
            seen.add(k)
            arr=np.load(DATA/"datasets"/("libero_spatial_t%d.npy"%t),allow_pickle=False)
            fingerprint=sha256(arr[i].tobytes()).hexdigest()
            assert fingerprint==r["init_sha256"] and DAMAGES[condition]==int(r["duration_steps"])
            pred=predictors[t]
            estimate=grasp_onset(pred)
            onset=estimate+15
            case=dict(task=t,init=i,condition=condition,duration=DAMAGES[condition],onset=onset,
                      grasp_estimate=estimate,window=[onset+5,onset+20],init_sha256=fingerprint,
                      calibration=pred.meta["id"])
            if k in prior:
                assert prior[k]==dict(case,key=prior[k]["key"])
            else:rows.append(case)
    assert seen==eligible and len(rows)==60
    random.Random(12142026).shuffle(rows)
    for j,r in enumerate(rows,13):r["key"]=f"d{j:02}"
    return dict(noise=42,horizon=220,split_sha256=pilot["split_sha256"],pilot=dev.digest(dev.FROZEN),
                seed=12142026,rules=dev.RULES,cases=rows,source=dev.digest(dev.__file__),
                wrapper=dev.digest(__file__),policy=dev.digest(CODE/"playground/dev_vote.py"),
                controls=pilot["source"])


def run():
    p=argparse.ArgumentParser()
    p.add_argument("--gpu",default="auto")
    p.add_argument("--index",type=int,default=0)
    p.add_argument("--parts",type=int,default=1)
    p.add_argument("--freeze",action="store_true")
    args=p.parse_args()
    if not 0<=args.index<args.parts<=4:raise ValueError("slicing")
    plan=expand()
    if args.freeze:
        EXTRA.mkdir(parents=True,exist_ok=True)
        if not PLAN.exists():dev.write(PLAN,plan)
    if not PLAN.exists() or json.loads(PLAN.read_text())!=plan:raise RuntimeError("unexpected plan")
    print("Plan",dev.digest(PLAN),"60 complementary episodes, pilot excluded",flush=True)
    if args.freeze:return
    with (EXTRA/"dataset.lock").open("a") as config:
        fcntl.flock(config,fcntl.LOCK_EX)
        stamp=dict(source=plan["source"],plan=dev.digest(PLAN),parts=args.parts,
                   rules=dev.RULES,noise=42,horizon=220,order=[r["key"] for r in plan["cases"]])
        protocol=EXTRA/"protocol.json"
        if not protocol.exists():dev.write(protocol,stamp)
        if json.loads(protocol.read_text())!=stamp:raise RuntimeError("do not change sharding")
    with (EXTRA/("shard%d.lock"%args.index)).open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        pilot=dev.STORE/"preflight/summary.json"
        pre=json.loads(pilot.read_text())
        assert pre["aa"] and pre["source"]==plan["source"]
        assert dev.digest(pilot.parent/"C.json")==dev.digest(pilot.parent/"A.json")==pre["paths"]["C"]["trace"]
        dev.STORE=EXTRA
        cases=plan["cases"][args.index::args.parts]
        todo=[r for r in cases if not (EXTRA/r["key"]/"summary.json").exists()]
        results=[]
        with dev.Models(["pi05-jepa","teacher"] if todo else [],args.gpu) as models:
            for case in cases:
                if (EXTRA/case["key"]/"invalid.json").exists():raise RuntimeError("A/A failure, inspect")
                result=dev.run(case,models)
                results.append(result)
                dev.write(EXTRA/("runs%d.json"%args.index),results)
            print("COMPLETE",args.index,len(results),sum(int(r["available"]) for r in results),
                  sum(len(r["paths"]) for r in results),flush=True)


if __name__=="__main__":run()
