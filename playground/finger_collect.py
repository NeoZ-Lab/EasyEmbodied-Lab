"""Capture blinded sensor inputs and evaluate the three actions in separate files."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from hashlib import sha256
import argparse
import json
import numpy as np

from .finger_task import FingerTrial,CHOICES,profile
from .finger_policy import STORE,digest,write,fingerprint
from .finger_data import DECISION,NETWORK
from .finger_watch import CALIBRATION
from .plans import FROZEN
from .timeline import Snapshot

HERE=Path(__file__).parent
SEEDS=range(60)


def stamps():
    paths=[HERE/(name+".py") for name in ("finger_collect","finger_task","finger_watch","finger_policy","finger_data",
          "kitchen","kitchen_rig","plans","predict","timeline","common")]
    return {f.name:digest(f) for f in [*paths,FROZEN,NETWORK,CALIBRATION,NETWORK.with_name("g1.npz")]}


def check(snap):
    return sha256(snap.state.tobytes()+snap.bias.tobytes()).hexdigest()


def collect(index):
    w=FingerTrial(index,lookup=False)
    initial=check(Snapshot(w))
    prefix=sha256()
    while not w.terminal and not w.reading:
        w.advance()
        if w.frame<=454:prefix.update(w.d.qpos.tobytes())
    if w.terminal or w.frame!=DECISION or not w.reading:raise ValueError("no decision "+str(index))
    evidence=w.reading
    point=Snapshot(w)
    code=check(point)
    trials={}
    for action in CHOICES:
        fork=point.restore()
        if check(Snapshot(fork))!=code:raise RuntimeError("different starting state")
        fork.choose(action)
        while not fork.terminal:fork.advance()
        trials[action]=dict(ok=fork.terminal=="success",frames=fork.frame,seconds=round(fork.clock,3),
                     tilt=round(fork.max_tilt,3),fallen=fork.fallen,error_mm=round(fork.miss*1000,3),
                     contact=fork.grasp_frames,lift_mm=round(fork.lift*1000,2),placed=fork.placed(),
                     closed=fork.closure>=.26,explanation=fork.headline,final=check(Snapshot(fork)))
    return evidence,dict(index=index,physical=profile(index)[0],case=w.case,initial=initial,common=prefix.hexdigest(),
                         code=fingerprint(evidence),frame=w.frame,anchor=code,trials=trials)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--workers",type=int,default=7)
    opts=parser.parse_args()
    source=stamps()
    observations={}
    outcomes=[]
    matched={}
    STORE.mkdir(exist_ok=True,parents=True)
    with ProcessPoolExecutor(max_workers=opts.workers) as pool:
        for e,result in pool.map(collect,SEEDS):
            assert frozenset(e)=={"schema","views","gap","offset","ratio","history"}
            observations[result["code"]]=e
            outcomes.append(result)
            record=result["initial"],result["common"]
            if matched.setdefault(result["physical"],record)!=record:raise ValueError("different physical start")
            if len(outcomes)%5==0:print("done",len(outcomes),len(observations),flush=True)
    if stamps()!=source:raise RuntimeError("source changed during trial")
    clean=sorted(observations.items())
    # No order, seeds, ids, fault annotations, outcomes or interventions go to the judge.
    write(STORE/"blind.json",dict(clean))
    write(STORE/"forks.json",dict(source=source,evidence=digest(STORE/"blind.json"),rows=outcomes))
    for name in CHOICES:
        print(name,sum(r["trials"][name]["ok"] for r in outcomes),len(outcomes))


if __name__=="__main__":main()
