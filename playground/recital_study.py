"""Evaluate every combination of two timed jams, plus the full interval."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import argparse
import json
from statistics import mean

from .common import ASSETS,HERE
from .recital import Recital
from .plans import FROZEN,frozen
from .predict import attach


def stamp():
    sources=[HERE/(f+".py") for f in ("instrument","key_reach","piano","locomotion","fingering",
                                       "recital","recital_study","common","plans")]
    return {p.name:sha256(p.read_bytes()).hexdigest() for p in [*sources,FROZEN]}


def play(args):
    task,seed,mode=args
    w=attach(Recital(seed,frozen("piano")["mode"] if mode=="flash" else mode,task))
    sig=sha256(w.d.qpos.tobytes()+w.d.qvel.tobytes()).hexdigest()
    while not w.terminal:w.advance()
    assert len(w.onsets)==w.actual
    blocked=sorted((w.original[i][0],w.original[i][1],length) for i,length in w.faults.items())
    return dict(task=task,seed=seed,mode=mode,initial=sig,notes=w.original,onsets=w.onsets,
                jams=blocked,changes=w.transitions,allocated=w.count-w.skipped,
                black=w.black_hits,fallen=w.fall,rejoins=w.gaps,elapsed=round(w.clock,2),**w.stats())


def summarize(rows):
    counts={}
    for task in ("spectrum","nocturne","crossfade"):
        choices=[r for r in rows if r["task"]==task]
        assert len({r["initial"] for r in choices})==1 and all(r["notes"]==choices[0]["notes"] for r in choices)
        for mode in sorted({r["mode"] for r in choices}):
            items=[r for r in choices if r["mode"]==mode]
            assert len({str(r["jams"]) for r in items})==len(items)
            for item in items:
                assert all(item["jams"]==r["jams"] for r in choices if r["seed"]==item["seed"])
                assert item["tp"]+item["fn"]==item["total"] and item["tp"]+item["fp"]==len(item["onsets"])
            def avg(key):
                values=[r[key] for r in items if r[key] is not None]
                return round(mean(values),3) if values else None
            counts[task+"/"+mode]=dict(n=len(items),tp=avg("tp"),fp=avg("fp"),fn=avg("fn"),
                total=avg("total"),f1=round(mean(r["f1"] for r in items),5),
                tilt=max(r["tilt"] for r in items),changes=round(mean(sum(r["changes"]) for r in items),1),
                timing=avg("timing"),reentry=avg("reentry"),falls=sum(r["fallen"] for r in items),black=avg("black"))
    return counts


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--workers",type=int,default=6)
    args=p.parse_args()
    jobs=[(t,0,m) for t in ("spectrum","nocturne") for m in ("anchor","flash")]
    jobs+=[("crossfade",seed,m) for seed in range(16) for m in ("direct","retry","flash")]
    source=stamp()
    rows=[]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for i,r in enumerate(pool.map(play,jobs),1):
            rows.append(r)
            if i%13==0:print(i,flush=True)
    assert stamp()==source
    counts=summarize(rows)
    for key,data in counts.items():print(key,data)
    path=ASSETS/"recital-study.json"
    tmp=path.with_suffix(".part")
    tmp.write_text(json.dumps(dict(source=source,rows=rows,counts=counts),allow_nan=False,separators=(",",":")))
    tmp.replace(path)


if __name__=="__main__":main()
