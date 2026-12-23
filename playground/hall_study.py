"""Paired fixed-map and sensing trials plus a colour search on the same 40 unseen grid layouts."""
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from statistics import mean
import argparse
import json

from .common import HERE,ASSETS,POLICIES
from .hall import Hall,START,route,CELL
from .predict import attach
from .timeline import Snapshot


def stamp():
    paths=[HERE/(f+".py") for f in ("hall","hall_study","legs","quadruped","locomotion","common")]
    paths+=[POLICIES/(r+".npz") for r in ("go2","g1")]
    return {p.name:sha256(p.read_bytes()).hexdigest() for p in paths}


def run(job):
    robot,seed,case=job
    ch="search" if case=="search" else "hall"
    w=attach(Hall(robot,seed,"direct" if case=="fixed" else "auto",ch))
    root=Snapshot(w)
    start=sha256(root.state.tobytes()+root.bias.tobytes()).hexdigest()
    while not w.terminal:w.advance()
    target=w.marks[w.color]
    blocked=set(w.true_cells)
    optimal=(len(route(START,target,blocked))-1)*CELL
    assert optimal>0 and (case=="search" or 17 in blocked)
    return dict(robot=robot,seed=seed,method=case,initial=w.map_initial,marks=w.marks,want=w.color,
                start=start,ok=w.terminal=="success",distance=round(w.length,4),optimal=round(optimal,4),
                t=round(w.clock,2),tilt=round(w.max_tilt,3),replans=w.replans,hits=w.hits,falls=int(w.fallen),
                explored=len(w.observed),discovered=w.goal==target)


def summarize(rows):
    counts={}
    for robot in ("go2","g1"):
        group={k:[r for r in rows if r["robot"]==robot and r["method"]==k]
               for k in ("fixed","auto","search")}
        assert len({len(a) for a in group.values()})==1
        for items in zip(*group.values()):
            for k in ("seed","initial"):assert all(r[k]==items[0][k] for r in items)
            assert items[0]["start"]==items[1]["start"]
        for case,items in group.items():
            def avg(field):return round(mean(r[field] for r in items),3)
            counts[robot+"_"+case]=dict(n=len(items),ok=sum(r["ok"] for r in items),
                hits=sum(r["hits"] for r in items),falls=sum(r["falls"] for r in items),
                hit_trials=sum(r["hits"]>0 for r in items),discovered=sum(r["discovered"] for r in items),
                duration=avg("t"),distance=avg("distance"),seen=avg("explored"),plans=avg("replans"),
                failed=[r["seed"] for r in items if not r["ok"]])
    return counts


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--workers",type=int,default=7)
    a=p.parse_args()
    jobs=[(robot,seed,case) for seed in range(9000,9040) for robot in ("go2","g1") for case in ("fixed","auto","search")]
    src=stamp()
    rows=[]
    with ProcessPoolExecutor(max_workers=a.workers) as pool:
        for i,r in enumerate(pool.map(run,jobs),1):
            rows.append(r)
            if i%20==0:print(i,flush=True)
    assert stamp()==src
    summary=summarize(rows)
    for name,part in summary.items():print(name,part,flush=True)
    out=ASSETS/"hall-study.json"
    tmp=out.with_suffix(".part")
    tmp.write_text(json.dumps(dict(source=src,rows=rows,counts=summary),separators=(",",":"),allow_nan=False))
    tmp.replace(out)


if __name__=="__main__":main()
