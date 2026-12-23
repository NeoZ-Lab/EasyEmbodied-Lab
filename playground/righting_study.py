"""Additional study, after the original 40 losses. Do not overwrite those results."""
from concurrent.futures import ProcessPoolExecutor
import argparse
from hashlib import sha256
import json
from statistics import median
from . import righting,restore_study
from .common import ASSETS,HERE
from .predict import attach
from .timeline import Snapshot

STRATEGIES=("leave","direct","blind","clearance")
SEEDS={"previous":range(9700,9740),"new":range(9800,9840)}
DEST=ASSETS/"upright-study.json"


def stamp():
    names=("righting.py","righting_study.py")
    return restore_study.stamp()|{x:sha256((HERE/x).read_bytes()).hexdigest() for x in names}|{
        "restore-study.json":sha256(restore_study.DEST.read_bytes()).hexdigest()}


def run(job):
    group,seed=job
    # The entire original tip group kept one common 5.3 N perturbation.
    w=attach(righting.Righting(seed,load=5.3 if group=="previous" else None))
    pre=sha256()
    while not w.waiting and not w.terminal:
        w.advance()
        if w.frame<=932:pre.update(w.d.qpos.tobytes())
    assert w.waiting and w.frame==949
    split=Snapshot(w)
    ref=sha256(split.state.tobytes()+split.bias.tobytes()).hexdigest()
    shared=dict(group=group,seed=seed,prefix=pre.hexdigest(),point=ref,reading=w.body_view,
              force=w.shock,tilted=bool(w.d.xmat[w.cup_id,8]<.3),start_error=round(w.miss*1000,2))
    rows=[]
    for mode in STRATEGIES:
        x=split.restore()
        x.turn_policy=mode
        while not x.terminal:x.advance()
        rows.append(shared|dict(mode=mode,actions=x.decisions,status=x.headline,
            ok=x.terminal=="success",hit=x.struck,fallen=x.fallen,frame=x.frame,
            error=round(x.miss*1000,2),tilt=round(x.max_tilt,2),
            upright=bool(x.d.xmat[x.cup_id,8]>.968),placed=x.placed(),
            closed=round(x.closure*1000,2),cleared=x.access_again,
            open_contact=x.open_again,close_contact=x.closed_after,held=x.n_turn,
            raised=round(x.up_mm,1),duration=round(x.clock,2)))
    return rows


def summary(records,previous):
    old={r["seed"]:r for r in previous if r["case"]=="tip" and r["policy"]=="flash"}
    seen={}
    for r in records:
        group,seed=r["group"],r["seed"]
        assert seed in SEEDS[group] and r["mode"] in STRATEGIES
        assert seen.setdefault((group,seed),r["point"])==r["point"]
        if group=="previous":
            original=old[seed]
            assert not original["ok"] and original["prefix"]==r["prefix"] and original["point"]==r["point"]
        assert r["frame"]<=2201
        if r["ok"]:
            assert r["placed"] and r["closed"]>=260 and not r["hit"] and not r["fallen"]
            assert r["held"]>=6 and r["raised"]>88
            if r["mode"]!="direct":assert min(r["open_contact"],r["close_contact"])>1
    def cell(name,mode):
        sub=[r for r in records if r["group"]==name and r["mode"]==mode]
        assert len(sub)==len(SEEDS[name]) and set(v["seed"] for v in sub)==set(SEEDS[name])
        total=lambda k:sum(int(v[k]) for v in sub)
        med=lambda k:round(float(median(v[k] for v in sub)),2)
        return dict(n=len(sub),tipped=total("tilted"),ok=total("ok"),hit=total("hit"),
                fall=total("fallen"),upright=total("upright"),on_pad=total("placed"),
                active=sum(int(v["reading"]["can"]) for v in sub),
                median=med("duration"),held=med("held"),error=med("error"),tilt=med("tilt"),
                refused=[v["seed"] for v in sub if not v["reading"]["can"]],
                failed=[v["seed"] for v in sub if not v["ok"]])
    return {name:{mode:cell(name,mode) for mode in STRATEGIES} for name in SEEDS}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--workers",type=int,default=8)
    args=parser.parse_args()
    src=stamp()
    old=json.loads(restore_study.DEST.read_text())["rows"]
    jobs=[(g,s) for g,seeds in SEEDS.items() for s in seeds]
    records=[]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for i,batch in enumerate(pool.map(run,jobs),1):
            records.extend(batch)
            if not i%4:print(i,len(records),flush=True)
    stats=summary(records,old)
    assert stamp()==src
    result=dict(source=src,rows=records,counts=stats,split=949,version=1)
    for k,group in stats.items():
        for mode,cell in group.items():
            print(k,mode,{a:b for a,b in cell.items() if a not in ("refused","failed")})
    tmp=DEST.with_suffix(".tmp")
    tmp.write_text(json.dumps(result,ensure_ascii=False,separators=(",",":"),allow_nan=False))
    tmp.replace(DEST)


if __name__=="__main__":main()
