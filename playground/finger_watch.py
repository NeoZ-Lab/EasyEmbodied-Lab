"""Three-step G1 finger prediction. Restricted to the first close command.

Calibration uses only separate healthy validation episodes, aligned by command
phase. The feature stream does not contain contact ids or planned fault times.
"""
from collections import deque
from functools import lru_cache
from hashlib import sha256
import json
import numpy as np

from .finger_data import NETWORK,HORIZON,SPOOL,PARTS,sense,command
from .predict import Model

CALIBRATION=NETWORK.with_name("finger-limit.json")


@lru_cache(maxsize=1)
def weights():
    m=Model.__new__(Model)
    with np.load(NETWORK,allow_pickle=False) as z:
        m.values={k:z[k] for k in z.files if k!="metadata"}
        m.meta=json.loads(str(z["metadata"]))
    if m.parity()>.00015 or m.meta["scene"]!="g1-fingers" or m.meta["horizon"]!=HORIZON:
        raise RuntimeError("finger predictor export failed")
    return m


def calibration():
    cfg=json.loads(CALIBRATION.read_text())
    if cfg["sha"]!=sha256(NETWORK.read_bytes()).hexdigest():raise RuntimeError("uncalibrated fingers")
    return cfg


class FingerWatch:
    def __init__(self,limit=None):
        self.weights=weights()
        self.limit=calibration()["limit"] if limit is None else limit
        self.recent=deque(maxlen=60)
        self.past=deque(maxlen=3)
        self.pending={}
        self.reset()

    def reset(self):
        self.past.clear()
        self.pending.clear()
        self.index=0
        self.last_start=None
        self.spikes=0
        self.is_hot=False
        self.score=None
        self.peak=0.
        self.recent.clear()
        self.window=deque(maxlen=4)

    def push(self,t,x,u):
        m=self.weights
        if len(self.past)==3:
            self.pending[t-1+HORIZON]=m.forecast(self.past,m.norm(u,"u"))
        x=m.norm(x,"x")
        self.past.append(m.net("online",x))
        issued=self.pending.pop(t,None)
        if issued is None:return
        actual=m.net("target",x)
        self.window.append(float(np.sqrt(np.mean((issued-actual)**2))))
        if len(self.window)<4:return
        self.score=float(np.mean(self.window))
        self.last_start=t-HORIZON
        self.peak=max(self.peak,self.ratio)
        self.recent.append(round(min(self.ratio,6.),3))
        self.spikes+=int(self.ratio>1. and not self.is_hot)
        self.is_hot=self.ratio>1.

    @property
    def ratio(self):return (self.score or 0.)/self.limit

    def step(self,w):
        if w.measure_fingers and w.reading is None:
            self.push(w.frame,sense(w),command(w))

    def packet(self):
        return dict(bucket="fingers",threshold=round(self.limit,5),
                    score=None if self.score is None else round(self.score,5),horizon=HORIZON,
                    origin=self.last_start,alarm=self.is_hot,count=self.spikes,peak=round(self.peak,2),
                    recent=list(self.recent))


def aligned(seed):
    m=FingerWatch(limit=1.)
    with np.load(SPOOL/f"{seed}.npz",allow_pickle=False) as d:
        # First observation is f498. The final five rows follow the end
        # of the close command and are excluded at the decision boundary.
        x,u=d["x"],d["u"]
        t=34+int(d["duration"])
        for i in range(t+1):m.push(i,x[i],u[max(i-1,0)])
    return m.score


def calibrate():
    scores=[aligned(seed) for seed in PARTS["valid"]]
    limit=max(.001,float(np.quantile(scores,.99)))
    checks=[aligned(seed) for seed in PARTS["test"]]
    config=dict(version=1,sha=sha256(NETWORK.read_bytes()).hexdigest(),limit=limit,
                statistic="mean of last 4 RMSE at commanded closure end",quantile=.99,
                valid=len(scores),test=len(checks),false_alerts=sum(s>limit for s in checks))
    print("healthy",config,"test range",min(checks),max(checks))
    CALIBRATION.write_text(json.dumps(config,separators=(",",":"),allow_nan=False))


if __name__=="__main__":calibrate()
