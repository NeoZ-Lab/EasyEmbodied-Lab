"""A separate LIBERO 3.2.3 worker for interactive play from two verified branch points.

One process owns the OpenGL and robosuite state. stdin accepts only typed, bounded
moves and named, pre-recorded action tapes. A private pipe can exchange the current two views for a bounded policy action.
No GPU model is imported into the simulator.
"""
from collections import deque
import base64
import io
import json
import os
import sys
import time

OUTPUT=sys.stdout
# Route upstream simulator banners to the server log, not the JSON stream.
if __name__=="__main__":sys.stdout=sys.stderr
os.environ.update(EMBODIED_RENDERER="cpu",EMBODIED_FAST_PREVIEW="0",LP_NUM_THREADS="4")
import numpy as np
from PIL import Image

from libero_lab.sim import Simulation
from libero_lab.snapshot import Snapshot, fingerprint
from libero_lab.experiment import signature
from libero_lab.control import Disturbance
from . import dev_assets
from paths import DATA

FORK=DATA/"playground"/"demos"/"fork"
MOVE_KEYS=set("wasdqezx")
HISTORY=30


def load(f):
    return json.loads(f.read_text())


def jpeg(obs):
    buf=io.BytesIO()
    Image.fromarray(np.concatenate((obs["front"],obs["wrist"]),axis=1)).save(buf,format="JPEG",quality=91)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def advance_prefix(sim,trace,stop):
    """Skip rendering unobserved frames, then restore the camera streams at the requested step."""
    # robosuite's set_enabled resets the observable clock. That changes the
    # substep sampled by the wrist camera despite a bit-identical solver state.
    # Keep the clocks running, skipping only the discarded RGB render calls.
    cameras=[(v,v._sensor,sim.obs[k]) for k,v in sim.env.env._observables.items() if k.endswith("_image")]
    try:
        for camera,original,image in cameras:
            def discarded(cache, value=image):return value
            discarded.__modality__=original.__modality__
            camera._sensor=discarded
        for e in trace[1:stop]:
            sim.obs,_,done,_=sim.env.step(e["action"])
            sim.t+=1
            if done:raise ValueError("early termination in archived prefix")
    finally:
        for camera,original,_ in cameras:camera._sensor=original


class HandRoom:
    def __init__(self,sim):
        self.sim=sim
        self.roots={}
        self.dev=None
        self.task=5
        self.tracks={}
        self.fault=None
        self.undo=deque(maxlen=HISTORY)
        self.basis=[]
        self.moves=[]

    def prepare(self,seed,start=85):
        if type(seed) is not int or seed not in [v["seed"] for v in load(FORK/"index.json")]:
            raise ValueError("unknown case")
        folder=FORK/str(seed)
        self.summary=load(folder/"summary.json")
        self.tapes={k:load(folder/(k+".json"))["rows"] for k in ("direct","hold","retry","long")
                    if k in self.summary["variants"]}
        trace=self.tapes["hold"]
        sim=self.sim
        sim.reset(seed,scripted=False)
        # Prime the real pixel buffers again before retaining either snapshot.
        advance_prefix(sim,trace,78)
        for i in range(78,86):
            row=trace[i]
            obs=sim.step_external(row["action"],row["stage"])
            if i in (80,85):
                if obs["front"].dtype!=np.uint8 or not obs["wrist"].any():
                    raise RuntimeError("live cameras not yet sampled")
                expected=self.summary["first_hash" if i==80 else "post_hash"]
                if fingerprint(sim)!=expected:raise RuntimeError("archived simulation hash mismatch")
                self.roots[i]=(Snapshot(sim),obs)
        self.tracks={80:tuple(self.tapes),85:tuple(x for x in self.tapes if x!="direct")}
        return self.restore(start)

    def prepare_study(self,record,start):
        self.dev=record
        self.task=record["task"]
        self.fault=Disturbance("slip",record["onset"],record["duration"],0.)
        folder=dev_assets.DEV/record["key"]
        self.tapes={name:load(folder/(name+".json"))["rows"] for name in record["paths"]}
        by_t={r["frame"]:r for r in record["anchors"]}
        if start not in by_t:raise ValueError("unknown study frame")
        self.tracks={t:tuple(r["tracks"]) for t,r in by_t.items()}
        # Select a shared path containing all requested roots, never a winning path.
        base=self.tracks[max(by_t)][0]
        trace=self.tapes[base]
        early=max(1,min(by_t)-2)
        sim=self.sim
        sim.reset(record["seed"],scripted=False)
        advance_prefix(sim,trace,early)
        for t in range(early,max(by_t)+1):
            obs=sim.step_external(trace[t]["action"],trace[t]["stage"])
            if t in by_t:
                r=by_t[t]
                if fingerprint(sim)!=r["digest"] or signature(obs,r["digest"])!=r["signature"]:
                    raise RuntimeError("study anchor image or integration mismatch")
                self.roots[t]=(Snapshot(sim),obs)
        return self.restore(start)

    def restore(self,t):
        if type(t) is not int or t not in self.roots:raise ValueError("bad starting frame")
        self.start=t
        root,obs=self.roots[t]
        root.restore()
        self.current=obs
        previous=self.tapes[self.tracks[t][0]][t]
        self.grip=1 if previous.get("command",previous["action"])[-1]>=0 else -1
        self.undo.clear()
        self.moves=[]
        self.manual=False
        self.basis=list(self.tracks[t])
        return self.render("restored")

    def render(self,kind="frame"):
        s=self.current
        state=s["state"]
        gap=abs(state[6]-state[7])*1000.
        data=dict(type=kind,record=self.start,f=self.sim.t,horizon=self.sim.horizon,
                  rgb=jpeg(s),success=s["success"],done=s["done"],grip=self.grip,
                  gap=round(gap,3),xyz_mm=[round(x*1000,2) for x in state[:3]],
                  undone=len(self.undo),manual=self.manual,matches=self.basis,stage=s["phase"],
                  action=s["action"],digest=fingerprint(self.sim))
        data["signature"]=signature(s,data["digest"])
        data["visual_matches"]=[k for k in self.basis if
             self.tapes[k][self.sim.t]["signature"]==data["signature"]]
        if kind=="restored":
            data.update(seed=self.sim.seed,tapes={k:len(self.tapes[k])-1 for k in self.tracks[self.start]},
                        anchor=self.roots[self.start][0].digest,physics="3.2.3",rate=self.sim.hz)
        return data

    def act(self,command):
        op=command.get("op")
        if op=="_observe":
            pair={k:base64.b64encode(np.ascontiguousarray(self.current[k],dtype=np.uint8)).decode("ascii")
                  for k in ("front","wrist")}
            return dict(type="policy_input",f=self.sim.t,task=self.task,prompt=self.sim.instruction,
                        state=np.asarray(self.current["state"]).tolist(),done=self.sim.done,**pair)
        if op=="reset":return self.restore(command.get("frame",self.start))
        if op=="undo":
            if not self.undo:return self.render("unchanged")
            snap,self.current,self.grip,self.manual,self.basis=self.undo.pop()
            snap.restore()
            self.moves.pop()
            return self.render("undo")
        if self.sim.done:return self.render("unchanged")
        if op=="tape":
            name=command.get("track")
            if name not in self.tracks[self.start]:raise ValueError("invalid replay")
            if self.sim.t+1>=len(self.tapes[name]):return self.render("unchanged")
            row=self.tapes[name][self.sim.t+1]
            action=row["command"] if self.dev else row["action"]
            label="动作带 · "+row["stage"]
        elif op=="_apply":
            action=np.asarray(command["action"],dtype=np.float64)
            if action.shape!=(7,) or not np.isfinite(action).all() or np.any(abs(action)>1.):
                raise ValueError("invalid policy movement")
            label="π₀.₅-JEPA · 现场重规划"
        elif op=="move":
            keys=command.get("keys",[])
            if not isinstance(keys,list) or not all(isinstance(k,str) and k in MOVE_KEYS for k in keys):
                raise ValueError("invalid move")
            grip=command.get("grip",self.grip)
            speed=command.get("speed",1)
            if type(grip) is not int or grip not in (-1,1) or type(speed) is not int or speed not in (1,2,3):
                raise ValueError("invalid control")
            v=np.array([("w" in keys)-("s" in keys),("a" in keys)-("d" in keys),("q" in keys)-("e" in keys)],float)
            v*=([0.,.08,.18,.34][speed]/max(1.,np.linalg.norm(v)))
            yaw=(("z" in keys)-("x" in keys))*.064*speed
            action=[*v,0.,0.,yaw,grip]
            label="手动控制"
        else:raise ValueError("unexpected action")
        self.undo.append((Snapshot(self.sim),self.current,self.grip,self.manual,self.basis))
        requested=action[-1]
        if self.fault:
            action,fault=self.fault.actuate(self.sim.t,action)
            if fault:label+=" · 滑脱"
        self.current=self.sim.step_external(action,label)
        self.manual=self.manual or op=="move"
        self.basis=[k for k in self.basis if self.sim.t<len(self.tapes[k]) and
                    self.tapes[k][self.sim.t]["action"]==self.current["action"]]
        self.moves.append(self.current["action"])
        self.grip=1 if requested>=0 else -1
        return self.render()


def send(data):
    print(json.dumps(data,ensure_ascii=False,separators=(',',':'),allow_nan=False),file=OUTPUT,flush=True)


def main():
    req=json.loads(sys.stdin.readline(1024))
    seed=req["seed"]
    t=time.monotonic()
    config=dev_assets.lookup(req["study"]) if req.get("study") else None
    sim=Simulation(seed=seed,task_id=config["task"] if config else 5,size=256)
    try:
        hand=HandRoom(sim)
        msg=hand.prepare_study(config,req["frame"]) if config else hand.prepare(seed,req.get("frame",85))
        msg["init_s"]=round(time.monotonic()-t,3)
        send(msg)
        for stream in sys.stdin:
            t=time.monotonic()
            data=hand.act(json.loads(stream))
            data["ms"]=round((time.monotonic()-t)*1000,2)
            send(data)
    finally:sim.close()


if __name__=="__main__":main()
