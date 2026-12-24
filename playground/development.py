"""Prospective 12-case LIBERO probe diagnostic. Use the original sim-venv.

Keep all scheduled cases, including no-alarm / no-motion / blocked / early exit.
Only the physics driver receives the disturbance. The evidence files (no labels)
are scored separately. No training / tuning or use of the validation partition.
"""
from __future__ import annotations
import argparse
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace
import time

os.environ.update(EMBODIED_RENDERER="cpu",EMBODIED_FAST_PREVIEW="0")
import numpy as np
from .branch import Simulation, Snapshot, Controller, Models, get_predictor, CFG, dump, stamp, gap, movie
from libero_lab.control import Disturbance, execute_tool, tool_options, rounded
from libero_lab.experiment import BranchPoint
from libero_lab.monitor import Predictor, robot
from paths import DATA, CODE
from paths.legacy import matches_source, source_path

STORE=DATA/"playground"/"study"/"dev12"
FROZEN=DATA/"experiments/ds1214/20261222-pilot/dev-plan.json"
RULES=dict(
    start="first stride boundary with a nonempty motion menu within the frozen half-open window",
    primary="require a sustained preceding close command, prefer regrip (20) then close (15); no other forced skill",
    coverage="split selected offline decisions from R alarms; if ineligible, fall back to C",
    baseline="C continues, A repeats C, H redraws with key 4 and a renewed monitor",
    suffix="B, guarded retry, hold 5; after hold use handback, guarded retry, or hold 5 more",
    guard="common final executor, no retry if jaws >= 2.5 mm; 40 total tool steps, stop by 220",
    scoring="official success flag, motion selected in advance, holdout never consulted")
PREFLIGHT=dict(key="preflight",task=5,init=37,onset=55,duration=15,condition="slip_long",window=[60,75])


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def check_plan():
    plan=json.loads(FROZEN.read_text())
    assert len(plan["cases"])==12 and plan["horizon"]==220 and plan["noise"]==42
    assert digest(DATA/"plans"/"v06-split-draft.csv")==plan["split_sha256"]
    for file,sha in plan["source"].items():assert matches_source(source_path(file),sha),file
    for row in plan["cases"]:
        assert row["task"] in (3,5,8) and 42<=row["init"]<=49
        arr=np.load(DATA/"datasets"/("libero_spatial_t%d.npy"%row["task"]),allow_pickle=False)
        assert row["init_sha256"]==sha256(arr[row["init"]].tobytes()).hexdigest()
        cfg=SimpleNamespace(**{**vars(CFG),"task":row["task"]})
        assert get_predictor(cfg).meta["id"]==row["calibration"]
    return plan


def stable(value):
    if isinstance(value,np.generic):return value.item()
    if isinstance(value,np.ndarray):return value.tolist()
    raise TypeError(type(value).__name__)


def write(path,data):
    dump(path,json.loads(json.dumps(data,default=stable,ensure_ascii=False,allow_nan=False)))


def controller_stamp(ctrl, candidate):
    """Hash causal state. Wall clock latency and observational logging are excluded."""
    m=ctrl.monitor
    rec=[ctrl.trial,ctrl.stage,ctrl.handback,ctrl.samples,ctrl.calls,ctrl.rua_steps,ctrl.first_alarm,
         list(ctrl.history),m.step,m.segment,m.streak,sorted(m.prev_alarms),
         [(q[0],q[1]) for q in m.pairs],m.short[0] if m.short else None,
         candidate.key if candidate else None,candidate.suggestion if candidate else None]
    h=sha256(json.dumps(rec,default=stable,sort_keys=True,allow_nan=False).encode())
    for a in [ctrl.prev,*ctrl.queue,*m.latents,m.short[1] if m.short else None]:
        if a is not None:h.update(np.ascontiguousarray(a).tobytes())
    if candidate:
        for a in (candidate.actions,candidate.probes["z"],candidate.probes["q"],candidate.probes["prediction"]):
            h.update(np.ascontiguousarray(a).tobytes())
    return h.hexdigest()


def menu(ctrl,candidate,obs):
    history=list(ctrl.history)
    grip=history[-1]["command"][-1][-1] if history else -1.
    return tool_options(obs["state"], grip, candidate.correction, 40, None, history)


def primary(ctrl,choices):
    if not ctrl.history or ctrl.stage not in ("准备抓取","合爪搬运"):return None
    if any(command[-1]<=0 for command in ctrl.history[-1]["command"]):return None
    by_name={x["tool"]:x for x in choices}
    return by_name.get("regrip") or by_name.get("close")


def hold(obs):
    p=np.asarray(obs["state"][:3])
    if not (np.all(p>=[-.50,-.46,.875]) and np.all(p<=[.40,.46,1.40])):return None
    return dict(tool="close",grip=1.,steps=5,target=rounded(p))


def retry(obs,remaining,prior):
    choices=tool_options(obs["state"],1.,np.zeros(3),remaining,prior,())
    return next((x for x in choices if x["tool"]=="retry_grasp"),None)


@dataclass
class Tape:
    rows:list
    images:list

    def copy(self): return Tape(self.rows[:],self.images[:])

    def record(self,sim,obs,controller=None,candidate=None,command=None,fault=None):
        self.rows.append(dict(t=obs["step"],ok=bool(obs["success"]),phase=obs["phase"],
                         state=obs["state"],action=obs["action"],gap=gap(obs),fault=fault,
                         command=None if command is None else np.asarray(command).tolist(),
                         sig=stamp(obs,sim),cs=controller_stamp(controller,candidate) if controller else None,
                         key=candidate.key if candidate else None,
                         recommendation=candidate.suggestion if candidate else None))
        self.images.append(np.concatenate([obs["front"],obs["wrist"]],axis=1))

    def save(self,path,name,encode=True):
        if encode:movie(path/(name+".mp4"),self.images)
        write(path/(name+".json"),self.rows)
        last=self.rows[-1]
        print("PATH",path.name,name,last["t"],int(last["ok"]),flush=True)
        return dict(success=last["ok"],steps=last["t"],trace=digest(path/(name+".json")),
                    video=digest(path/(name+".mp4")) if encode else None)

    def point(self,sim,path):
        snap=Snapshot(sim)
        snap.save(path,[r["action"] for r in self.rows[1:]])
        return snap


class Session:
    def __init__(self,row,models,sim,path):
        self.row,self.models,self.sim,self.path=row,models,sim,path
        self.cfg=SimpleNamespace(**{**vars(CFG),"task":row["task"]})
        self.pred=get_predictor(self.cfg)
        self.trial=f"{sim.base_task}/{row['init']}/42"
        self.disturb=Disturbance("slip",row["onset"],row["duration"],0.)
        self.paths={}
        self.report=dict(case=row,trial=self.trial,paths=self.paths,first=None,selected=None,
                         alarm=None,coverage="no_candidate",aa=None,second=None,probe=None,
                         guard={},nominal=None,available=False,source=digest(__file__))

    def controller(self,step=0,redraw=False):
        ctrl=Controller(self.models,self.cfg,self.sim.instruction,self.trial,self.sim.horizon,self.pred)
        ctrl.handback=redraw
        ctrl.monitor.step=step-1
        return ctrl

    def step(self,tape,obs,cmd,stage,ctrl=None,candidate=None):
        action,label=self.disturb.actuate(obs["step"],cmd)
        result=self.sim.step_external(action,stage)
        tape.record(self.sim,result,ctrl,candidate,cmd,label)
        return result

    def execute(self,tape,obs,tool):
        for _ in range(tool["steps"]):
            if obs["done"]:break
            cmd=execute_tool(tool,obs["state"])
            obs=self.step(tape,obs,cmd,tool["tool"])
        return obs

    def finish(self,tape,obs,name,ctrl=None,candidate=None):
        """C and A are pre-advanced at the branch. A handback gets a fresh draw."""
        if ctrl is None:ctrl=self.controller(obs["step"],True)
        while not obs["done"]:
            if candidate is None:
                ctrl.advance(obs,None)
                candidate=ctrl.candidate(obs)
            cmd,stage,_=ctrl.dispatch(obs,candidate,"C")
            obs=self.step(tape,obs,cmd,stage,ctrl,candidate)
            candidate=None
        self.paths[name]=tape.save(self.path,name,name!="A")
        return tape

    def fork(self):
        sim=self.sim
        obs=sim.reset(self.row["init"],scripted=False)
        ctrl=self.controller()
        tape=Tape([],[])
        tape.record(sim,obs)
        begin,end=self.row["window"]
        while not obs["done"]:
            t=obs["step"]
            ctrl.advance(obs,None)
            cand=ctrl.candidate(obs)
            if cand and begin<=t<end:
                choices=menu(ctrl,cand,obs)
                if any(x["steps"] for x in choices):
                    snap=Snapshot(sim)
                    point=BranchPoint(snap,ctrl.clone(),obs,cand,[(r,None) for r in tape.rows[:-1]],{})
                    point.archive(self.path/"first.npz")
                    first=primary(ctrl,choices)
                    self.report.update(first=t,first_sha=snap.digest,alarm=cand.suggestion,
                      first_alarm=ctrl.first_alarm,flags=cand.reasons,choices=[x["tool"] for x in choices],
                      issued_stage=ctrl.stage,stage=cand.stage,selected=first["tool"] if first else None,
                      candidate=cand.key,signals={k:float(v) for k,v in cand.signals.items()
                          if k in ("e31","e5","p90","grip","motion","overlap","streak") and v is not None},
                      prefix=controller_stamp(ctrl,cand),coverage="no_safe_primary")
                    assert controller_stamp(point.controller,cand)==self.report["prefix"]
                    return point,tape,first
            cmd,stage,_=ctrl.dispatch(obs,cand,"C")
            obs=self.step(tape,obs,cmd,stage,ctrl,cand)
        self.paths["C"]=tape.save(self.path,"C")
        return None,tape,None

    def clean(self,snap,obs,tape,name,tool=None):
        snap.restore()
        assert stamp(obs,self.sim)==tape.rows[-1]["sig"]
        copy=tape.copy()
        if tool:obs=self.execute(copy,obs,tool)
        self.finish(copy,obs,name)

    def latent(self,obs,reader):
        # A read-only copy of the feature extractor with a separate sampler.
        # These probes do not consume a draw or alter state in any policy branch.
        _,_,p,_=reader.sample(obs,4)
        return self.pred.project(p["z"],p["q"])

    def compare(self,point,tape,first):
        obs,sim=point.obs,self.sim
        snap=point.sim
        fresh=point.controller.clone()
        assert stamp(obs,sim)==tape.rows[-1]["sig"]
        c=self.finish(tape.copy(),obs,"C",fresh,point.candidate)
        snap.restore()
        assert stamp(obs,sim)==tape.rows[-1]["sig"]
        fresh=point.controller.clone()
        if controller_stamp(fresh,point.candidate)!=self.report["prefix"]:raise RuntimeError("branch state changed")
        a=self.finish(tape.copy(),obs,"A",fresh,point.candidate)
        self.report["aa"]=self.paths["A"]["trace"]==self.paths["C"]["trace"] and a.rows==c.rows
        if not self.report["aa"]:
            write(self.path/"invalid.json",self.report)
            raise RuntimeError("A/A diverged. Stopping the executor.")
        if self.row["key"]=="preflight":
            self.report.update(coverage="preflight_pass")
            return
        self.clean(snap,obs,tape,"H")
        if first is None:return

        # First skill is fixed before comparing second-stage policies.
        snap.restore()
        recent=[]
        reader=self.controller()
        for i in range(first["steps"]):
            if obs["done"]:break
            if i in (first["steps"]-10,first["steps"]-5):
                recent.append(self.latent(obs,reader))
            cmd=execute_tool(first,obs["state"])
            obs=self.step(tape,obs,cmd,first["tool"])
        if obs["done"]:
            self.paths["B"]=tape.save(self.path,"B")
            self.report.update(coverage="primary_terminal")
            return
        t=obs["step"]
        if t!=self.report["first"]+first["steps"]:raise RuntimeError("bad skill length")
        second=tape.point(sim,self.path/"second.npz")
        remain=40-first["steps"]
        pre_retry=retry(obs,remain,first["tool"])
        probe=hold(obs)
        self.report.update(second=t,second_sha=second.digest,first_tool=first,coverage="probe_unavailable",
             guard=dict(retry_before=pre_retry is not None,hold_before=probe is not None))
        self.clean(second,obs,tape,"B")
        if pre_retry:self.clean(second,obs,tape,"D_retry",pre_retry)
        if probe is None:return

        second.restore()
        recent.append(self.latent(obs,reader))
        nominal=np.tile(execute_tool(probe,obs["state"]),(5,1))
        expected=self.pred.predict(recent,robot(obs["state"]),nominal)
        saved=dict(instruction=np.asarray(sim.instruction),source=np.array(t),duration=np.array(5),
                   first=np.asarray(first["tool"]),remaining=np.asarray(remain),
                   nominal=nominal,expected=expected,history=np.stack(recent))
        for k in ("state","front","wrist"):saved[k+"_before"]=np.array(obs[k],copy=True)
        obs=self.execute(tape,obs,probe)
        if obs["done"]:
            self.paths["hold"]=tape.save(self.path,"hold")
            self.report.update(coverage="probe_terminal")
            return
        assert obs["step"]==t+5
        third=tape.point(sim,self.path/"after.npz")
        self.report.update(probe=t+5,after_sha=third.digest)
        for k in ("state","front","wrist"):saved[k+"_after"]=np.array(obs[k],copy=True)
        z=self.latent(obs,reader)
        signals,_=Predictor.measure(expected,z,robot(obs["state"]))
        saved.update(after=z,**{k:np.asarray(v) for k,v in signals.items()})
        np.savez_compressed(self.path/"evidence.npz",**saved)
        after=retry(obs,remain-5,"close")
        more=hold(obs)
        self.report["guard"].update(retry_after=after is not None,hold_after=more is not None)
        # D/hold and P/handback coincide: same observation, noise and executor.
        self.clean(third,obs,tape,"hold")
        if after:self.clean(third,obs,tape,"P_retry",after)
        if more:self.clean(third,obs,tape,"P_more",more)
        self.report.update(coverage="comparable",available=True,evidence=digest(self.path/"evidence.npz"),
                           readout_calls=reader.samples,e5=signals["e5"])


def run(row,models):
    key=row["key"]
    path=STORE/key
    path.mkdir(exist_ok=True)
    if (path/"summary.json").is_file():
        record=json.loads((path/"summary.json").read_text())
        if record["case"]!=row or record["source"]!=digest(__file__):raise RuntimeError("frozen input changed")
        for name,rec in record["paths"].items():
            assert digest(path/(name+".json"))==rec["trace"]
            if rec["video"]:assert digest(path/(name+".mp4"))==rec["video"]
        return record
    start=time.monotonic()
    print("BEGIN",key,row["task"],row["init"],row["condition"],flush=True)
    sim=Simulation(seed=row["init"],task_id=row["task"],size=256)
    try:
        trial=Session(row,models,sim,path)
        point,tape,first=trial.fork()
        print("FORK",key,trial.report["first"],trial.report["alarm"],trial.report["selected"],flush=True)
        if point:trial.compare(point,tape,first)
        summary=trial.report
        if key=="preflight" and not summary["aa"]:raise RuntimeError("preflight not passed")
        summary["wall"]=round(time.monotonic()-start,3)
        write(path/"summary.json",summary)
        print("END",key,summary["aa"],summary["coverage"],len(summary["paths"]),summary["wall"],flush=True)
        return summary
    finally:sim.close()


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--gpu",default="auto")
    p.add_argument("--check",action="store_true")
    args=p.parse_args()
    plan=check_plan()
    print("Checked",len(plan["cases"]),"scheduled cases",digest(FROZEN),flush=True)
    if args.check:return
    STORE.mkdir(exist_ok=True,parents=True)
    import fcntl
    with (STORE/"runner.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        protocol=dict(plan=digest(FROZEN),rules=RULES,source=digest(__file__),horizon=220,
                      noise=42,order=[x["key"] for x in plan["cases"]])
        existing=STORE/"protocol.json"
        if existing.is_file() and json.loads(existing.read_text())!=protocol:
            raise RuntimeError("protocol has changed. Use separate storage.")
        if not existing.exists():write(existing,protocol)
        todo=[r for r in [PREFLIGHT]+plan["cases"] if not (STORE/r["key"]/"summary.json").exists()]
        with Models(["pi05-jepa","teacher"] if todo else [],args.gpu) as models:
            run(PREFLIGHT,models)
            results=[]
            for case in plan["cases"]:
                results.append(run(case,models))
                write(STORE/"runs.json",results)
            assert len(results)==12
            print("COMPLETE",len(results),sum(r["available"] for r in results),
                  sum(len(r["paths"]) for r in results),flush=True)


if __name__=="__main__":main()
