"""Score frozen V0.6 masks from isolated before/after observations, without outcome access."""
from __future__ import annotations
import argparse
import json
import os
from hashlib import sha256
from pathlib import Path
import numpy as np

from paths import DATA, CODE
from libero_lab.control import rounded, select_tool, tool_options
from inference.client import Models

STORE=DATA/"playground"/"study"/"dev12"
PLAN=DATA/"experiments/ds1214/20261222-pilot/dev-plan.json"
MASKS=("D","P0","P1","P2","P3","swap","reverse","mask")
DESC=(
    ("close","maintain the grip in place for five more steps",5,1.),
    ("retry_grasp","open and retreat only if the fingers are empty at execution, otherwise hand back",15,-1.),
    ("handback","return control and replan from the current observation",0,1.),
)


def digest(p):
    return sha256(Path(p).read_bytes()).hexdigest()


def write(path,x):
    new=path.with_suffix(".new")
    new.write_text(json.dumps(x,separators=(",",":"),ensure_ascii=False,allow_nan=False)+"\n")
    new.replace(path)


def menu(state,reverse=False):
    result=[]
    for i,(name,desc,n,grip) in enumerate(DESC[::-1] if reverse else DESC):
        target=np.asarray(state[:3])+[0.,0.,.065 if name=="retry_grasp" else 0.]
        result.append(dict(letter=chr(65+i),tool=name,description=desc,steps=n,grip=grip,
                           target=rounded(target),unit="m",coordinate_frame="world"))
    return result


def gap(state):
    return round(float(abs(state[6]-state[7])*1000),4)


def packet(sample,other,mode):
    """The causal mask controls every RPC field, including action targets and history."""
    if mode not in MASKS:raise ValueError(mode)
    now=mode=="D"
    pre=mode in ("D","P0","mask")
    visual=mode in ("P2","P3","reverse","swap")
    initial=sample["state_before"]
    obs=dict(state=initial if pre else sample["state_after"])
    for k in ("front","wrist"):obs[k]=sample[k+("_after" if visual else "_before")]
    t=int(sample["source"])
    prior=str(sample["first"])
    remaining=int(sample["remaining"])-(0 if now else 5)
    signal=dict(requested_grip="close",gap_before_mm=gap(initial),
                stage="immediate choice" if now else "choose the action after a 5 step hold",
                view_step=t+5 if visual else t)
    if not pre:
        signal.update(gap_after_mm=gap(obs["state"]),elapsed_steps=5,
                      wrist_dz_mm=round(float(obs["state"][2]-initial[2])*1000,3))
    if mode in ("P3","swap","reverse"):
        residual=other if mode=="swap" else sample
        signal["action_conditioned_5step_latent_rmse"]=round(float(residual["e5"]),6)
    if mode=="mask":
        signal["retry_allowed_after_hold"]=any(x["tool"]=="retry_grasp" for x in
              tool_options(sample["state_after"],1.,np.zeros(3),remaining,"close",()))
    history=[dict(t=t,state=rounded(initial),tool=prior)]
    return (menu(initial,mode=="reverse"),obs,str(sample["instruction"]),history,
            "合爪搬运",signal,remaining,1,prior)


def fingerprint(args):
    choices,obs,*other=args
    h=sha256(json.dumps([choices,rounded(obs["state"]),other],ensure_ascii=False,sort_keys=True).encode())
    for k in ("front","wrist"):h.update(np.ascontiguousarray(obs[k]).tobytes())
    return h.hexdigest()


def peer(item,samples):
    keys=sorted(samples)
    start=keys.index(item)
    candidates=keys[start+1:]+keys[:start]
    for same_instruction in (True,False):
        for key in candidates:
            if (str(samples[item]["first"])==str(samples[key]["first"])
                    and (not same_instruction or str(samples[item]["instruction"])==str(samples[key]["instruction"]))):
                return key
    return None


def requests(samples):
    cases={}
    for name,row in samples.items():
        other=peer(name,samples)
        for mode in MASKS:
            if mode=="swap" and other is None:continue
            cases[name+"/"+mode]=packet(row,samples.get(other),mode)
    return cases


def run():
    a=argparse.ArgumentParser()
    a.add_argument("--gpu",default="auto")
    args=a.parse_args()
    plan=json.loads(PLAN.read_text())
    if not all((STORE/r["key"]/"summary.json").is_file() and not (STORE/r["key"]/"invalid.json").exists()
               for r in plan["cases"]):
        raise RuntimeError("all scheduled runs must have ended before scoring")
    evidence={r["key"]:STORE/r["key"]/"evidence.npz" for r in plan["cases"]}
    samples={}
    for name,path in evidence.items():
        if path.is_file():
            with np.load(path,allow_pickle=False) as data:
                samples[name]=dict(data)
    prompts=requests(samples)
    log=STORE/"choices.json"
    source=dict(plan=digest(PLAN),policy=digest(__file__),head=digest(CODE/"inference/rua.py"),
                evidence={k:digest(evidence[k]) for k in samples},pairs={k:peer(k,samples) for k in samples})
    if log.exists():
        prev=json.loads(log.read_text())
        if prev["source"]!=source:raise RuntimeError("different protocol")
        results=prev["choices"]
    else:results={}
    todo=[k for k in prompts if k not in results]
    write(log,dict(source=source,choices=results))
    with Models(["rua"] if todo else [],args.gpu) as models:
        for key in todo:
            args=prompts[key]
            option,response=select_tool(models["rua"],*args)
            scores={o["tool"]:float(response["scores"][o["letter"]]) for o in args[0]}
            results[key]=dict(choice=option["tool"],digest=fingerprint(args),ms=response["total_ms"],scores=scores)
            write(log,dict(source=source,choices=results))
            print("RUA",key,option["tool"],response["total_ms"],flush=True)
    print("Scored",len(samples),len(results),flush=True)


if __name__=="__main__":run()
