"""Collect interventions from an identical physics and predictor state at grasp tick 21."""
from __future__ import annotations

import argparse
import multiprocessing as mp

from .catalog import create
from .cup_policy import ACTIONS, STORE, key, evidence
from .evaluate import world_for, save
from .plans import frozen
from .timeline import Snapshot

SEEDS=(*range(8),*range(440,456))


def collect(job):
    seed,challenge=job
    w=world_for("home",challenge,"flash",seed)
    while not (w.current=="grasp" and w.phase_age==21):
        if w.frame>95 or w.terminal:raise ValueError("no decision point")
        w.advance()
    before=evidence(w)
    if not before:raise RuntimeError("missing inputs")
    root=Snapshot(w)
    outcomes={}
    for tool in ACTIONS:
        test=root.restore()
        test.cup_selector=tool
        test.advance()
        # The first part of the next step cannot change either pre-grasp image.
        assert test.fine_checks==int(tool=="inspect") and test.skipped_checks==int(tool=="reuse")
        hit=test.rescans
        while not test.terminal:test.advance()
        outcomes[tool]=dict(ok=int(test.terminal=="success"),time=round(test.clock,2),
                            hand_attempts=test.attempts["grasp"],turns=test.fine_checks,
                            first_reaim=hit,fall=int(test.upright()<.49),state=test.headline)
    return dict(seed=seed,scenario=challenge,digest=key(before),evidence=before,results=outcomes)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--workers",type=int,default=6)
    args=p.parse_args()
    STORE.mkdir(exist_ok=True,parents=True)
    assert frozen("home")["id"]=="protect_progress"
    create("home")
    tasks=[(s,ch) for s in SEEDS for ch in ("normal","shift")]
    with mp.get_context("fork").Pool(args.workers) as workers:
        rows=workers.map(collect,tasks)
    stimuli=[]
    for a,b in zip(rows[::2],rows[1::2]):
        assert a["seed"]==b["seed"]
        av,bv=a["evidence"],b["evidence"]
        assert {k:v for k,v in av.items() if k not in ("scores","peak")}=={
            k:v for k,v in bv.items() if k not in ("scores","peak")}
        stimuli.extend((av,bv))
    save(STORE/"evidence.json",stimuli)
    save(STORE/"pairs.json",[{k:v for k,v in r.items() if k!="evidence"} for r in rows])
    print(len(stimuli),"matched decisions",len({key(x) for x in stimuli}),"distinct")
    for ch in ("normal","shift"):
        r=[z for z in rows if z["scenario"]==ch]
        print(ch,"inspect",sum(z["results"]["inspect"]["ok"] for z in r),
              "reuse",sum(z["results"]["reuse"]["ok"] for z in r),
              "fired",sum(z["evidence"]["peak"]>1 for z in r))

if __name__=="__main__":main()
