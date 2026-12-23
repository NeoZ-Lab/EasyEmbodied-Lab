"""Paired docking evaluation across two set speeds, with a drag pulse at the higher speed."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import hashlib
from pathlib import Path
import json
import statistics
from .cart import Delivery,TASKS,GOAL
from .common import ASSETS,POLICIES,HERE
from .timeline import Snapshot
from .predict import attach

METHODS=("direct","scaled","auto")


def trial(config):
    ch,seed,method=config
    world=attach(Delivery(seed,method,ch))
    state=Snapshot(world)
    start=hashlib.sha256(state.state.tobytes()+state.bias.tobytes()).hexdigest()
    while not world.terminal:world.advance()
    return dict(challenge=ch,seed=seed,method=method,start=start,cmd=round(float(world.drive),6),
                start_x=round(world.start_x,6),steps=world.frame,stop=world.finish_at,success=world.terminal=="success",
                xy=world.state()["cart"]["p"],x_cm=round((float(world.base[0])-GOAL)*100,2),
                tilt=round(world.tilt,3),fallen=world.fallen,bimanual=world.both,hands=world.counter,
                force_alarm=world.monitor.spikes if world.monitor else None)


def stamp():
    paths=[HERE/p for p in ("cart.py","cart_study.py","locomotion.py","common.py")]+[POLICIES/"g1.npz"]
    return {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def summary(rows):
    out={}
    for ch in TASKS:
        d={m:[r for r in rows if r["method"]==m and r["challenge"]==ch] for m in METHODS}
        n=len(d["auto"])
        assert all(len(x)==n for x in d.values())
        for items in zip(*d.values()):
            for k in ("seed","cmd","start"):assert len(set(r[k] for r in items))==1
        result={}
        for m,rr in d.items():
            delta=Counter(int(a["success"])-int(b["success"]) for a,b in zip(rr,d["scaled"]))
            result[m]=dict(n=n,ok=sum(r["success"] for r in rr),falls=sum(r["fallen"] for r in rr),
                           both=sum(bool(r["bimanual"]) for r in rr),wins=delta[1],harm=delta[-1],
                           error=round(statistics.median(abs(r["x_cm"]) for r in rr),2),
                           lean=round(max(r["tilt"] for r in rr),2))
        out[ch]=result
    return out


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--workers",default=6,type=int)
    args=p.parse_args()
    source=stamp()
    cfg=[(ch,seed,m) for ch in TASKS for seed in range(8100,8140) for m in METHODS]
    rows=[]
    with ProcessPoolExecutor(args.workers) as pool:
        for i,r in enumerate(pool.map(trial,cfg),1):
            rows.append(r)
            if i%40==0:print(i,flush=True)
    assert source==stamp()
    result=summary(rows)
    print(json.dumps(result),flush=True)
    target=ASSETS/"cart-study.json"
    tmp=target.with_suffix(".part")
    tmp.write_text(json.dumps(dict(rows=rows,counts=result,source=source),separators=(",",":"),allow_nan=False))
    tmp.replace(target)


if __name__=="__main__":main()
