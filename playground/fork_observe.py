"""Re-run the 80 -> 85 decision with a static menu and a frozen predictive readout.

Keep observations separate from labels, score all policies *before* the join. This
is a development diagnostic on known examples, not a confirmatory experiment.
Run in the original sim env after playground.branch.
"""
from __future__ import annotations
import argparse
import csv
import json
import os
from pathlib import Path
import time

from .branch import (DATA, EPISODES, DEST, CFG, dump, stamp, gap, rounded, Snapshot,
                     Simulation, Controller, Models, select_tool, execute_tool, get_predictor)
from libero_lab.monitor import Predictor, robot
from libero_lab.control import EMPTY_JAWS, tool_options
import numpy as np

SAMPLES=DATA/"playground/training/handback-observations"
SEEDS=(32,33,34,35,37,38,39,40)
ORDER=("D","P0","P1","P2","P3","swap","reverse")
NAMES=("close","retry_grasp","handback")


def acquire(models,calibration,seed,row):
    folder=EPISODES/row["episode_id"]
    trace=[json.loads(line) for line in (folder/"trace.jsonl").read_text().splitlines()[:81]]
    meta=json.loads((folder/"meta.json").read_text())
    sim=Simulation(seed=seed,task_id=5,size=256)
    out={}
    try:
        obs=sim.reset(seed,scripted=False)
        ctrl=Controller(models,CFG,sim.instruction,meta["trial"],sim.horizon,calibration)
        history=[]
        for t,step in enumerate(trace):
            if t:obs=sim.step_external(step["action"],step["phase"])
            assert stamp(obs,sim)==step["signature"]
            if t in (70,75,80):
                _,_,p,_=ctrl.sample(obs,4)
                history.append(calibration.project(p["z"],p["q"]))
        assert int(obs["step"])==80
        for k in ("front","wrist","state"):out[k+"80"]=np.array(obs[k],copy=True)
        hold=dict(tool="close",target=rounded(obs["state"][:3]),grip=1.,steps=5)
        # Schedule the nominal commands once. Actual small Cartesian servo corrections
        # after step 80 must never enter the predicted operand of the error.
        nominal=np.tile(execute_tool(hold,obs["state"]),(5,1))
        expected=calibration.predict(history,robot(obs["state"]),nominal)
        out.update(instruction=np.asarray(sim.instruction),expected=expected,nominal=nominal)
        actual=[]
        for _ in range(5):
            cmd=execute_tool(hold,obs["state"])
            actual.append(cmd)
            obs=sim.step_external(cmd,"原地闭爪 · 读取反馈")
        assert int(obs["step"])==85
        for k in ("front","wrist","state"):out[k+"85"]=np.array(obs[k],copy=True)
        _,_,p,_=ctrl.sample(obs,4)
        actual_latent=calibration.project(p["z"],p["q"])
        current=robot(obs["state"])
        signals,_=Predictor.measure(expected,actual_latent,current)
        out.update(latent85=actual_latent,e5=np.array(signals["e5"]),motion=np.array(signals["motion"]),
                   grip=np.array(signals["grip"]),actions=np.asarray(actual))
        # Reject drift without looking at any outcomes.
        saved=json.loads((DEST/str(seed)/"hold.json").read_text())["rows"][85]
        assert saved["signature"]==stamp(obs,sim)
        np.savez_compressed(SAMPLES/f"{seed}.npz",**out)
        print("forecast",seed,round(signals["e5"],5),round(signals["motion"]*1000,3),
              round(signals["grip"]*1000,3),flush=True)
    finally:sim.close()


def menu(state,immediate=False,reverse=False):
    # Deliberately hide post-probe eligibility from the preselector. Guard only
    # after binding; a guarded retry becomes an explicit handback, not a resample.
    p=np.asarray(state[:3],dtype=float)
    tools=[
        dict(tool="close",target=rounded(p),steps=5,grip=1.,
             description="maintain the grip in place for five steps"),
        dict(tool="retry_grasp",target=rounded(p+[0,0,.065]),steps=15,grip=-1.,
             description="if the fingers are empty at execution, open and retreat; otherwise hand back"),
        dict(tool="handback",target=rounded(p),steps=0,grip=1.,
             description="return control and replan from the current observation")]
    if immediate:
        assert abs(state[6]-state[7])>=EMPTY_JAWS
        tools.pop(1)
    if reverse:tools.reverse()
    return [dict(x,letter=chr(65+i),unit="m",coordinate_frame="world") for i,x in enumerate(tools)]


def proposal(case,other,mode):
    pre=mode in ("D","P0")
    visual=mode in ("P2","P3","swap","reverse")
    st=case["state80" if pre else "state85"]
    obs={"state":st,**{k:case[k+("85" if visual else "80")] for k in ("front","wrist")}}
    evidence=dict(requested_grip="close",gap_before_mm=gap({"state":case["state80"]}),
                  stage="immediate choice" if mode=="D" else "choose the action after a 5 step hold",
                  view_step=85 if visual else 80)
    if not pre:
        evidence.update(gap_after_mm=gap(obs),elapsed_steps=5,
                        wrist_dz_mm=round(float(st[2]-case["state80"][2])*1000,3))
    if mode in ("P3","swap","reverse"):
        src=other if mode=="swap" else case
        evidence.update(action_conditioned_5step_latent_rmse=round(float(src["e5"]),6))
    # Coordinates are firm before capture for every P policy. They are re-bound
    # to the measured pose only by the common bounded executor.
    choices=menu(case["state80"],immediate=mode=="D",reverse=mode=="reverse")
    hist=[dict(t=80,state=rounded(case["state80"]),tool="regrip")]
    return choices,obs,hist,evidence


def run_vote(model,case,other,mode):
    choices,obs,hist,evi=proposal(case,other,mode)
    pick,raw=select_tool(model,choices,obs,str(case["instruction"]),hist,"合爪搬运",evi,
                         20 if mode=="D" else 15,1,"regrip")
    chosen=pick["tool"]
    if mode=="D":
        path={"close":"hold","handback":"direct"}[chosen]
        guarded=False
    else:
        legal={o["tool"] for o in tool_options(case["state85"],1.,[0.,0.,0.],15,"regrip",[])}
        guarded=chosen=="retry_grasp" and chosen not in legal
        path="hold" if guarded else {"close":"long","handback":"hold","retry_grasp":"retry"}[chosen]
    return dict(tool=chosen,path=path,guarded=guarded,ms=raw["total_ms"],
                scores={o["tool"]:round(float(raw["scores"][o["letter"]]),7) for o in choices})


def run(args):
    SAMPLES.mkdir(exist_ok=True,parents=True)
    with (DATA/"reports/v05-stress/pairs.csv").open() as f:
        rows={int(r["seed"]):r for r in csv.DictReader(f) if r["fault"]=="slip" and r["tools"]=="regrip"}
    need=[n for n in SEEDS if not (SAMPLES/f"{n}.npz").exists()]
    if need:
        cal=get_predictor(CFG)
        if cal is None:raise ValueError("Expected the frozen five-step readout")
        with Models(["pi05-jepa"],args.gpu) as models:
            for n in need:acquire(models,cal,n,rows[n])
    cases={}
    for n in SEEDS:
        with np.load(SAMPLES/f"{n}.npz",allow_pickle=False) as z:cases[n]={k:z[k] for k in z.files}
    missing=[n for n in SEEDS if not (SAMPLES/f"{n}-votes.json").exists()]
    if missing:
        with Models(["rua"],args.gpu) as models:
            for n in missing:
                case=cases[n]
                other=cases[SEEDS[(SEEDS.index(n)+1)%len(SEEDS)]]
                results={}
                for name in ORDER:
                    results[name]=run_vote(models["rua"],case,other,name)
                rec=dict(seed=n,e5=float(case["e5"]),motion_mm=float(case["motion"])*1000,
                      gap_error_mm=float(case["grip"])*1000,swapped_e5=float(other["e5"]),votes=results)
                dump(SAMPLES/f"{n}-votes.json",rec)
                print("voted",n,[x["path"] for x in results.values()],flush=True)
    votes={n:json.loads((SAMPLES/f"{n}-votes.json").read_text()) for n in SEEDS}
    final={s["seed"]:s for s in json.loads((DEST/"index.json").read_text())}
    for n,entry in votes.items():
        for name,x in entry["votes"].items():
            assert x["path"] in final[n]["variants"]
            x["success"]=final[n]["variants"][x["path"]]["success"]
            x["steps"]=final[n]["variants"][x["path"]]["steps"]
    dump(DEST/"measures.json",votes)
    for name in ORDER:print(name,sum(int(v["votes"][name]["success"]) for v in votes.values()),len(votes))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--gpu",default="auto")
    run(p.parse_args())
