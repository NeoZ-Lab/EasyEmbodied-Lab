"""CPU state-JEPA monitor with a causal observation queue and a frozen validation threshold."""
from collections import deque
from functools import lru_cache
import json
import numpy as np

from .features import command, observation
from .spec import OUT, FAMILIES, FEATURE_VERSION, HORIZON


class Model:
    def __init__(self,scene):
        with np.load(OUT/(scene+".npz"),allow_pickle=False) as w:
            self.meta=json.loads(str(w["metadata"]))
            self.values={k:w[k] for k in w.files if k!="metadata"}
        if (self.meta["scene"],self.meta["version"],self.meta["horizon"])!=(scene,FEATURE_VERSION,HORIZON[scene]):
            raise RuntimeError("Unexpected dynamics checkpoint")
        if self.parity()>.00015:raise RuntimeError("Dynamics export failed parity check")

    def norm(self,x,key):
        return np.clip((x-self.values[key+"_mean"])/self.values[key+"_std"],-7.,7.)

    def net(self,name,x):
        a=self.values
        x=x@a[name+".0.weight"].T+a[name+".0.bias"]
        x=x/(1.+np.exp(-np.clip(x,-40.,40.)))
        return x@a[name+".2.weight"].T+a[name+".2.bias"]

    def forecast(self,z,u):
        block=np.concatenate([z[2],z[2]-z[1],z[1]-z[0],u],axis=-1)
        return z[2]+self.net("pred",block)

    def parity(self):
        a=self.values
        x=a["check_x"]
        forecast=self.forecast([self.net("online",x[:,i]) for i in range(3)],a["check_u"])
        target=self.net("target",x[:,3])
        return max(float(np.max(np.abs(forecast-a["check_y"]))),float(np.max(np.abs(target-a["check_target"]))))


@lru_cache(maxsize=5)
def model(scene):
    return Model(scene)


def bucket(w):
    if w.scene in ("arm","home"):
        if w.mode=="manual":return "manual"
        stage=w.current or (w.goal[w.step_id] if w.step_id<len(w.goal) else "verify")
        return stage+"_"+str(max(0,w.phase_age-1)//10)
    if w.scene in ("go2","g1"):
        return "phase_"+str(w.step_id)+"_"+str(int(abs(w.current_cmd[2])>.46))
    return "phrase"


@lru_cache(maxsize=1)
def limits():
    file=OUT/"thresholds.json"
    return json.loads(file.read_text())["scenes"] if file.exists() else {}


class Watch:
    def __init__(self,world):
        self.weights=m=model(world.scene)
        self.limit=float(m.meta["threshold"])
        self.base_limit=self.limit
        self.phase="init"
        self.h=int(m.meta["horizon"])
        x=m.norm(observation(world),"x")
        self.past=deque([m.net("online",x)],maxlen=3)
        self.pending={}
        self.score=None
        self.frame=-1
        self.spikes=0
        self.is_hot=False
        self.peak=0.
        self.recent=deque(maxlen=60)
        self.last_alarm=-999
        self.first_alarm=None
        self.last_start=-1
        self.over=0

    def step(self,w):
        """Encode the issued action with past features before reading the outcome at t."""
        m=self.weights
        t=w.frame
        if self.frame>=t:raise RuntimeError("duplicate observation")
        self.frame=t
        if len(self.past)==3:
            self.pending[t-1+self.h]=m.forecast(self.past,m.norm(command(w),"u"))
        x=m.norm(observation(w),"x")
        self.past.append(m.net("online",x))
        issued=self.pending.pop(t,None)
        if issued is None:return
        actual=m.net("target",x)
        self.score=float(np.sqrt(np.mean((issued-actual)**2)))
        self.last_start=t-self.h
        self.phase=bucket(w)
        self.limit=limits().get(w.scene,{}).get(self.phase,{}).get("threshold",self.base_limit)
        ratio=self.score/self.limit
        self.recent.append(round(min(6.,ratio),3))
        self.peak=max(self.peak,ratio)
        self.over=self.over+1 if ratio>1. else 0
        self.is_hot=bool(ratio>1.)
        if ratio>1. and t-self.last_alarm>=17:
            self.spikes+=1
            self.last_alarm=t
            if self.first_alarm is None:self.first_alarm=t

    def packet(self):
        return dict(bucket=self.phase,threshold=round(self.limit,5),score=None if self.score is None else round(self.score,5),
                    horizon=self.h,origin=self.last_start,alarm=self.is_hot,
                    count=self.spikes,peak=round(self.peak,2),recent=list(self.recent))


def attach(w):
    if w.scene in FAMILIES and (OUT/(w.scene+".npz")).exists():
        w.monitor=Watch(w)
    return w


if __name__=="__main__":
    for k in FAMILIES:
        m=model(k)
        print(k,"parity",m.parity(),"threshold",round(m.meta["threshold"],5))
