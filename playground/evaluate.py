"""Run paired counterfactuals offline with the same physics and controllers as the studio."""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
from hashlib import sha256
import json
import multiprocessing as mp
import os
from pathlib import Path
import time

import mujoco as mj
import numpy as np

from .catalog import create
from .common import ASSETS, DT, HERE, ROOT
from .plans import frozen, FROZEN
from .predict import attach, model, limits
from .spec import FAMILIES, OUT

SCHEMA=2
# Bump is a command at a fixed simulation frame, not a different initial configuration.
CONDITIONS={
    "arm":{"normal":"flash direct", "layout":"flash direct", "jam":"flash direct"},
    "home":{"normal":"flash auto direct", "shift":"flash auto direct", "jam":"flash auto direct",
            "routine":"flash auto direct","closed":"flash direct","regress":"flash direct"},
    "go2":{"normal":"flash fixed direct", "clear":"flash", "bump":"flash"},
    "g1":{"normal":"flash fixed direct", "clear":"flash", "bump":"flash", "station":"flash",
          "offset":"flash reach", "resist":"flash reach"},
    "piano":{k:"flash auto direct retry" for k in ("normal","clean","slow","pulse")},
}
BUMP=162


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def audit_files():
    names=["arm","catalog","common","cup_policy","features","instrument","legs","locomotion","optic","piano",
           "plans","predict","quadruped","readiness","spec","workbench","evaluate"]
    paths=[HERE/(name+".py") for name in names]
    paths += [OUT/(key+".npz") for key in FAMILIES]+[OUT/"thresholds.json"]
    # The locomotion policies and state predictors have overlapping filenames.
    # List exactly the dependencies of this suite, keyed by portable relative path.
    paths += [ROOT/"policies"/(name+".npz") for name in ("go2","g1")]
    paths += [OUT/"manifest.json",FROZEN]
    return {str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else p.name:digest(p) for p in paths}


def conditions(scene,start,n):
    for challenge,modes in CONDITIONS[scene].items():
        unique=set()
        for seed in range(start,start+n):
            if scene=="piano":
                # Identical score, dynamics and injected notes are one experiment.
                faults=tuple(create(scene,seed,"auto",challenge).faults.items())
                if faults in unique:continue
                unique.add(faults)
            for mode in modes.split():
                yield scene,challenge,mode,seed


def world_for(scene,challenge,policy,seed):
    selected=frozen(scene)["mode"] if policy=="flash" else policy
    w=attach(create(scene,seed,selected,"normal" if challenge=="bump" else challenge))
    if w.monitor is None:raise RuntimeError("missing predictor")
    w.use_prediction=policy=="flash" and scene in ("home","piano")
    return w


def trial(job):
    scene,challenge,policy,seed=job
    w=world_for(*job)
    init=sha256(w.d.qpos.tobytes()+w.d.mocap_pos.tobytes()).hexdigest()[:20]
    peak=hot=0
    ticks=[]
    while not w.terminal:
        if challenge=="bump" and w.frame==BUMP:w.control("bump")
        if w.frame>2200:raise RuntimeError((job,"did not stop"))
        w.advance()
        hot+=int(w.monitor.is_hot)
        if w.monitor.last_alarm==w.frame:ticks.append(w.frame)
        peak=max(peak,w.monitor.peak)
    r=dict(scene=scene,challenge=challenge,policy=policy,seed=seed,
           initial=init,success=int(w.terminal=="success"),reason=w.headline,frames=w.frame,
           seconds=round(w.clock,3),alarms=ticks,hot=hot,peak_ratio=round(peak,3))
    if scene in ("arm","home"):
        repeated=sum(max(0,w.attempts[i]-1) for i in w.goal)
        samples=w.stroke_samples
        r.update(repeats=repeated,regressions=w.violations,blocked=int(bool(w.blocked)),
                 travelled=[k for k in w.goal if w.passed(k)],attempts=w.attempts,
                 premature=sum(int(z["seen"] and not z["physical"]) for z in samples),
                 false_accept=sum(int(z["passed"] and not z["physical"]) for z in samples),
                 false_reject=sum(int(not z["passed"] and z["physical"]) for z in samples),
                 inspections=len(samples),measurements=samples)
        if scene=="home":
            r.update(checked=w.fine_checks,skipped=w.skipped_checks,reaimed=w.rescans,
                     lift_mm=round(w.max_lift*1000,2),placed=int(w.on_mat()),gap_mm=round(w.gap()*1000,2),
                     upright=round(w.upright(),5),held=int(w.grasped),door=int(w.passed("door")))
    elif scene in ("go2","g1"):
        r.update(hits=w.hits,falls=int(w.fallen),arrived=int(w.arrived),decision=w.decision,
                 contacted=int(w.pressed is not None),presses=w.presses,realigns=w.realigns,hand_retries=w.hand_retries,travel=round(w.travel,3),
                 press_mm=round(w.peak*1000,3),tilt=round(w.max_pitch,2),
                 closure=w.closure if w.barrier_frame is not None else 0,
                 turn=w.scan_start,range=w.view.get(1),at=w.reached,press_frame=w.pressed)
    elif scene=="piano":
        r.update(**w.stats(),falls=int(w.fall),max_translation=round(w.max_travel,4),late=w.late,
                 faults=list(w.faults.items()),onsets=w.actual,recovered=len(w.recover))
    return r


def avg(values):
    v=[x for x in values if x is not None]
    return round(sum(v)/len(v),4) if v else None


def aggregate(runs):
    if len({r["seed"] for r in runs})!=len(runs):
        raise RuntimeError("repeated seed in one condition")
    correct=[r for r in runs if r["success"]]
    bad=[r for r in runs if not r["success"]]
    out=dict(n=len(runs),ok=len(correct),passed_time=avg(r["seconds"] for r in correct),
             seconds=avg(r["seconds"] for r in runs),alarms=sum(bool(r["alarms"]) for r in runs),
             failures=dict(Counter(r["reason"] for r in bad)),
             examples=[r["seed"] for r in bad][:4],example=runs[0]["seed"])
    for key in ("hits","falls","arrived","contacted","presses","realigns","hand_retries","tp","fp","fn","late","recovered",
                "checked","skipped","reaimed","repeats","regressions","held","placed","door",
                "premature","false_accept","false_reject","inspections","blocked"):
        if key in runs[0]:out[key]=sum(r[key] for r in runs)
    for key in ("travel","tilt","press_mm","timing","reentry","f1","gap_mm","lift_mm"):
        if key in runs[0]:out[key]=avg(r[key] for r in runs)
    if "tilt" in runs[0]:out["max_tilt"]=max(r["tilt"] for r in runs)
    if "f1" in runs[0]:
        out["micro_f1"]=round(2*out["tp"]/max(1,2*out["tp"]+out["fp"]+out["fn"]),6)
    return out


def compare(rows):
    tables={}
    for scene in FAMILIES:
        tables[scene]={}
        for ch,strategies in CONDITIONS[scene].items():
            groups=defaultdict(list)
            for r in rows:
                if r["scene"]==scene and r["challenge"]==ch:groups[r["policy"]].append(r)
            if not groups:continue
            data=tables[scene][ch]={k:aggregate(groups[k]) for k in strategies.split()}
            baseline={r["seed"]:r for r in groups["flash"]}
            for k in strategies.split()[1:]:
                if len(baseline)!=len(groups[k]):raise ValueError("incomplete pairing")
                score="f1" if scene=="piano" else "success"
                delta=[]
                for r in groups[k]:
                    b=baseline[r["seed"]]
                    if b["initial"]!=r["initial"] or b.get("faults")!=r.get("faults"):
                        raise RuntimeError("unmatched tests")
                    delta.append(b[score]-r[score])
                data[k].update(gain=sum(v>0 for v in delta),harm=sum(v<0 for v in delta),delta=avg(delta))
    return tables


def default(v):
    if isinstance(v,np.generic):return v.item()
    raise TypeError(type(v).__name__)


def save(p,r):
    temp=p.with_name(p.name+"."+str(os.getpid())+".tmp")
    temp.write_text(json.dumps(r,default=default,ensure_ascii=False,allow_nan=False,separators=(',',':'))+"\n")
    temp.replace(p)


def run():
    parser=argparse.ArgumentParser()
    parser.add_argument("--workers",type=int,default=6)
    parser.add_argument("--start",type=int,default=200)
    parser.add_argument("--count",type=int,default=24)
    parser.add_argument("--scenes",nargs="+",choices=FAMILIES,default=list(FAMILIES))
    parser.add_argument("--name",default="paired")
    parser.add_argument("--publish",action="store_true")
    args=parser.parse_args()
    if not args.name.replace("-","").replace("_","").isalnum():parser.error("invalid name")
    if args.publish and set(args.scenes)!=set(FAMILIES):parser.error("only complete suites can be published")
    if not (1<=args.count<=1000 and 0<=args.start<=10000-args.count and 1<=args.workers<=24):parser.error("range")
    start=time.monotonic()
    path=ROOT/"qa"/args.name
    path.mkdir(parents=True,exist_ok=True)
    manifest=json.loads((OUT/"manifest.json").read_text())
    limits()
    hashes=audit_files()
    for scene in args.scenes:
        create(scene); model(scene)
    tasks=[t for scene in args.scenes for t in conditions(scene,args.start,args.count)]
    result=[]
    print(f"{len(tasks)} simulations with {args.workers} workers",flush=True)
    with mp.get_context("fork").Pool(args.workers) as workers,(path/"running.jsonl").open("w") as f:
        for i,row in enumerate(workers.imap_unordered(trial,tasks,chunksize=2),1):
            f.write(json.dumps(row,ensure_ascii=False,default=default,allow_nan=False)+"\n")
            result.append(row)
            if i%32==0 or i==len(tasks):
                f.flush()
                print(f"{i:4}/{len(tasks)}   {row['scene']}   {time.monotonic()-start:.1f}s",flush=True)
    records=sorted(result,key=lambda r:(r["scene"],r["challenge"],r["policy"],r["seed"]))
    save(path/"runs.json",records)
    tables=compare(records)
    summary=dict(schema=SCHEMA,created=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                 mj=mj.__version__,tick=DT,count=len(records),start=args.start,n=args.count,
                 bump=BUMP,summary=tables,models=manifest,sha=hashes,
                 frozen={k:frozen(k)["id"] for k in FAMILIES},records_sha=digest(path/"runs.json"))
    save(path/"review.json",summary)
    if args.publish:
        if hashes!=audit_files():raise RuntimeError("sources changed during evaluation, rerun before publishing")
        ASSETS.mkdir(parents=True,exist_ok=True)
        save(ASSETS/"runs.json",records)
        save(ASSETS/"review.json",summary)
    for scene,groups in tables.items():
        for name,results in groups.items():
            print(scene,name, "  ".join(f"{k}: {m['ok']}/{m['n']} ({m.get('micro_f1','–')})" for k,m in results.items()))
    print("Artifacts at",path)

if __name__=="__main__":run()
