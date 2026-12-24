"""Additional development experiment. Delay intervention while the original controller recovers.

Execute in sim-venv. Jobs only use development rows that have a verified C trace.
All late actions are forked after a causal detector fires. No task labels, injected
commands, object positions or end flags feed the detector or Fast-RUA.
"""
import argparse
import fcntl
import json
from pathlib import Path
import time

import numpy as np

from . import development as dev
from . import late_policy as policy
from .late_policy import measure
from libero_lab.control import tool_options
from paths import DATA,CODE

ROOT=DATA/"playground/study"
STORE=ROOT/"delayed"


def read(p):return json.loads(p.read_text())


def setup():
    pilot=dev.check_plan()
    rest=read(ROOT/"dev60/dev-plan.json")
    assert rest["pilot"]==dev.digest(dev.FROZEN) and rest["source"]==dev.digest(dev.__file__)
    cases=pilot["cases"]+rest["cases"]
    assert len(cases)==len({(x["task"],x["init"],x["condition"]) for x in cases})==72
    assert all(x["task"] in (3,5,8) and 42<=x["init"]<=49 for x in cases)
    specs=dict(cases=cases,protocol=policy.PROTOCOL,
               sources={p.name:dev.digest(p) for p in map(Path,(__file__,dev.__file__,policy.__file__,
                        CODE/"playground/late_vote.py",CODE/"libero_lab/control.py",CODE/"inference/rua.py"))},
               scope="Exploratory development analysis after inspection of pilot and some development traces. "
                     "No independent validation claim. Retain abstentions and all visible failures.")
    STORE.mkdir(parents=True,exist_ok=True)
    f=STORE/"schedule.json"
    if not f.exists():dev.write(f,specs)
    if read(f)!=specs:raise RuntimeError("changed delayed experiment")
    return specs


def replay(row,models,folder,trace,check,duplicate):
    begin=time.monotonic()
    task=row["task"]
    key=row["key"]
    print("BEGIN",key,task,row["init"],row["condition"],check["loss"],check["at"],flush=True)
    sim=dev.Simulation(seed=row["init"],task_id=task,size=256)
    try:
        session=dev.Session(row,models,sim,folder)
        sim=session.sim
        tape=dev.Tape([],[])
        t=check["at"]
        assert t%5==0 and t+15<220
        obs=sim.reset(row["init"],scripted=False)
        reader=session.controller()
        latents=[]
        obs_minus_5=None
        for i,r in enumerate(trace[:t+1]):
            if i:obs=sim.step_external(r["action"],r["phase"])
            assert not obs["done"] and obs["step"]==i
            assert dev.stamp(obs,sim)==r["sig"],(key,i)
            tape.images.append(np.concatenate([obs["front"],obs["wrist"]],axis=1))
            tape.rows.append(r)
            if i in (t-15,t-10,t-5):
                latents.append(session.latent(obs,reader))
                if i==t-5:obs_minus_5=np.asarray(obs["state"]).copy()
        assert measure(tape.rows)==check
        snapshot=tape.point(sim,folder/"origin.npz")
        issued=np.array([r["command"] for r in tape.rows[-5:]])
        expected=session.pred.predict(latents,dev.robot(obs_minus_5),issued)
        after=session.latent(obs,reader)
        signals,_=dev.Predictor.measure(expected,after,dev.robot(obs["state"]))
        assert reader.samples==4
        np.savez_compressed(folder/"evidence.npz",instruction=sim.instruction,t=np.array(t),
            state=np.array(obs["state"],copy=True),front=obs["front"],wrist=obs["wrist"],history=issued,
            old=obs_minus_5,expected=expected,after=after,e5=signals["e5"])
        # The original policy requested open for the entire half second. Only the
        # ordinary open-gripper inspection and retreat tools are eligible here.
        choices=tool_options(obs["state"],float(issued[-1,6]),np.zeros(3),40,None,())
        byname={v["tool"]:v for v in choices}
        session.clean(snapshot,obs,tape,"redraw")
        if duplicate:
            session.clean(snapshot,obs,tape,"A")
            assert session.paths["A"]["trace"]==session.paths["redraw"]["trace"]
        for tag,tool in [("inspect","inspect"),("back","retry_grasp")]:
            if tool not in byname:continue
            action=byname[tool]
            assert action["grip"]<0 and action["steps"]<=15
            session.clean(snapshot,obs,tape,tag,action)
        result=dict(digest=snapshot.digest,signature=tape.rows[-1]["sig"],
                    legal=[x["tool"] for x in choices],paths=session.paths,reads=reader.samples,
                    evidence=dev.digest(folder/"evidence.npz"),e5=float(signals["e5"]),wall=round(time.monotonic()-begin,2))
        print("END",key,result["wall"],flush=True)
        return result
    finally:sim.close()


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--gpu",default="auto")
    p.add_argument("--upto",type=int,default=72)
    p.add_argument("--present",action="store_true",help="process only original traces already complete")
    p.add_argument("--check",action="store_true")
    a=p.parse_args()
    if not 1<=a.upto<=72:raise ValueError("bad bound")
    plan=setup()
    with (STORE/"runner.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        todo=[]
        total=active=0
        for i,row in enumerate(plan["cases"][:a.upto],1):
            key=row["key"]
            ref=ROOT/("dev12" if i<=12 else "dev60")/key
            if not (ref/"summary.json").exists():
                if a.present:continue
                raise RuntimeError("missing base case "+key)
            meta=read(ref/"summary.json")
            assert meta["case"]==row and meta["source"]==plan["sources"]["development.py"]
            trace=ref/"C.json"
            assert dev.digest(trace)==meta["paths"]["C"]["trace"]
            check=measure(read(trace))
            active+=int(check["trigger"])
            total+=1
            dest=STORE/key
            head=dict(episode=row,check=check,input=meta["paths"]["C"]["trace"],protocol=dev.digest(STORE/"schedule.json"))
            if (dest/"summary.json").exists():
                previous=read(dest/"summary.json")
                assert all(previous[k]==v for k,v in head.items())
                for name,record in previous.get("paths",{}).items():
                    assert dev.digest(dest/(name+".json"))==record["trace"]
                    assert not record["video"] or dev.digest(dest/(name+".mp4"))==record["video"]
                continue
            dest.mkdir(exist_ok=True)
            if check["trigger"]:todo.append((row,dest,trace,head))
            elif not a.check:dev.write(dest/"summary.json",head)
        print("CHECK",total,"late triggers",active,"pending",len(todo),flush=True)
        if a.check or not todo:return
        with dev.Models(["pi05-jepa","teacher"],a.gpu) as models:
            for row,folder,trace,head in todo:
                result=replay(row,models,folder,read(trace),head["check"],row["key"]=="d01")
                dev.write(folder/"summary.json",{**head,**result})
        print("COMPLETE",total,active,flush=True)


if __name__=="__main__":main()
