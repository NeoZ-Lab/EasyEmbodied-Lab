"""Matched kitchen trials. Whole episodes, one free-base physics world per run."""
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from statistics import median
import argparse
import json

from .common import HERE,ASSETS,POLICIES
from .kitchen import Kitchen
from .plans import frozen,FROZEN
from .predict import attach
from .timeline import Snapshot

TRIALS=(("kitchen","flash"),("kitchen-shift","direct"),("kitchen-shift","flash"),
        ("kitchen-slip","once"),("kitchen-slip","flash"),("kitchen-return","once"),("kitchen-return","flash"),
        ("kitchen-closed","flash"),("kitchen-full","once"),("kitchen-full","flash"))


def stamp():
    paths=[HERE/(name+".py") for name in ("kitchen","kitchen_rig","kitchen_study","common","locomotion","plans")]
    paths+=[POLICIES/"g1.npz",FROZEN]
    return {p.name:sha256(p.read_bytes()).hexdigest() for p in paths}


def run(job):
    seed,challenge,mode=job
    control=frozen("home")["mode"] if mode=="flash" else mode
    w=attach(Kitchen(seed,control,challenge))
    init=Snapshot(w)
    code=sha256(init.state.tobytes()+init.bias.tobytes()).hexdigest()
    prefix=sha256()
    fence={"kitchen":227,"kitchen-return":720,"kitchen-shift":227,"kitchen-slip":334,"kitchen-closed":455,"kitchen-full":562}[challenge]
    while not w.terminal:
        w.advance()
        if w.frame<=fence:prefix.update(w.d.qpos.tobytes())
    return dict(seed=seed,task=challenge,mode=mode,initial=code,common=prefix.hexdigest(),
                ok=w.terminal=="success",frame=w.frame,place=w.placed(),close=w.closure>=.26,
                opened=w.entered,open_contacts=w.opening_contacts,access=w.access,
                tilt=round(w.max_tilt,3),grip=w.grasp_frames,handle=w.at_handle,
                regressed=w.violations,doorloss=w.door_losses,regrip=w.regrips,reslide=w.retries,
                lift=round(w.lift*1000,2),error=round(w.miss*1000,2),
                door=round(w.closure*1000,2),base=round(float(w.d.qpos[0]),4),
                elapsed=round(w.clock,2),fallen=w.fallen,
                location=[round(float(v)*1000,3) for v in w.initial],
                lever=w.latest_check,result=w.headline)


def summarize(rows):
    counts={}
    reference={}
    for r in rows:
        key=r["task"],r["seed"]
        proof=r["initial"],r["common"]
        if reference.setdefault(key,proof)!=proof:raise ValueError("different starting point "+str(key))
    for task,mode in TRIALS:
        records=[r for r in rows if r["task"]==task and r["mode"]==mode]
        assert records and len({r["seed"] for r in records})==len(records)
        def total(key):return sum(r[key] for r in records)
        def middle(key):return round(median(r[key] for r in records),2)
        counts[task+"/"+mode]=dict(n=len(records),ok=total("ok"),falls=total("fallen"),
               opened=total("opened"),placed=total("place"),closed=total("close"),pickup=total("regrip"),door=total("reslide"),
               lost=total("regressed"),error=middle("error"),time=middle("elapsed"),lift=middle("lift"),
               failed=[r["seed"] for r in records if not r["ok"]])
    return counts


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--workers",type=int,default=6)
    a=p.parse_args()
    assert frozen("home")["id"]=="protect_progress"
    source=stamp()
    jobs=[(seed,*task) for seed in range(9100,9140) for task in TRIALS]
    rows=[]
    with ProcessPoolExecutor(max_workers=a.workers) as pool:
        for i,r in enumerate(pool.map(run,jobs),1):
            rows.append(r)
            if not i%28:print(i,flush=True)
    assert stamp()==source
    result=summarize(rows)
    for name,item in result.items():print(name,{k:v for k,v in item.items() if k!="failed"})
    path=ASSETS/"kitchen-study.json"
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(dict(source=source,rows=rows,counts=result),allow_nan=False,separators=(",",":")))
    tmp.replace(path)


if __name__=="__main__":main()
