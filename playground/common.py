"""Shared time base, small MJCF helpers and pose serialization for living sessions."""
from __future__ import annotations
from collections import deque
from pathlib import Path
import math
import os
import time
from xml.etree import ElementTree as ET

import mujoco as mj
import numpy as np

from paths import DATA

HERE = Path(__file__).resolve().parent
ROOT = DATA / "playground"
DEPS = ROOT / "deps"
ASSETS = ROOT / "assets"
POLICIES = ROOT / "policies"
DT = .04
FPS = 25
TAU = math.tau
# Palette is authored in sRGB, as are the MJCF display colours.
INK = "202b3b"
STEEL = "728492"
METAL = "adc3cf"
CERAMIC = "eff0eb"
WHITE = "faf9f4"
GREEN = "11ac8c"
CYAN = "34c6cd"
ORANGE = "f27e46"
BLUE = "4181ce"
WOOD = "c69a79"
CREAM = "e3cdb3"


def s(x):
    if isinstance(x,(tuple,list,np.ndarray)):
        return " ".join(str(v) for v in x)
    if isinstance(x,bool):
        return "true" if x else "false"
    return str(x)


def rgba(hex_,alpha=1.):
    hex_=hex_.lstrip("#")
    return s([int(hex_[i:i+2],16)/255 for i in (0,2,4)] + [alpha])


def elem(root,tag,**kwargs):
    return ET.SubElement(root,tag,{k.rstrip("_"):s(v) for k,v in kwargs.items() if v is not None})


def body(parent,name,pos,**kwargs):
    return elem(parent,"body",name=name,pos=pos,**kwargs)


def shape(parent,kind,pos,size,color,*,name=None,solid=False,alpha=1.,**opts):
    if not solid:
        opts.update(contype=0,conaffinity=0)
        opts.setdefault("mass",0)
    return elem(parent,"geom",name=name,pos=pos,size=size,type=kind,rgba=rgba(color,alpha),**opts)


def box(parent,pos,dims,color,**kw):
    """Box dimensions are full extents."""
    return shape(parent,"box",pos,np.array(dims,dtype=float)*.5,color,**kw)


def cyl(parent,pos,r,height,color,**kw):
    return shape(parent,"cylinder",pos,[r,height*.5],color,**kw)


def vec(*v):
    return np.asarray(v,dtype=float)


def point(a,prec=5):
    return np.round(np.asarray(a,dtype=float),prec).tolist()


def blend(x):
    x=min(1.,max(0.,float(x)))
    return x*x*(3.-2.*x)


def limit(angle):
    return math.atan2(math.sin(angle),math.cos(angle))


def clamp(x,a,b):
    return min(b,max(a,x))


def step_n(m,d,n):
    mj.mj_step(m,d,nstep=n)


def xml_model(root):
    return mj.MjModel.from_xml_string(ET.tostring(root,encoding="unicode"))


def metric(label,value,unit="",ratio=None):
    return [label,str(value),unit,None if ratio is None else round(clamp(float(ratio),0.,1.),3)]


class World:
    """One deterministic control session. The model is shared, MjData is private."""
    title = ""
    camera = {}
    markings = ()
    trail = True
    agents = "局部控制"
    dist = ""
    steps = ()
    learn_name = None

    def __init__(self,model,scene,seed=0,mode="auto"):
        self.m, self.scene, self.seed, self.mode=model,scene,int(seed),mode
        self.d=mj.MjData(model)
        self.rng=np.random.default_rng(self.seed)
        self.frame=0
        self.terminal=""
        self.headline=""
        self.note=""
        self.skills=[]
        self.step_id=0
        self.progress=0.
        self.keys=set()
        self.alert=""
        self.alert_until=-1
        self.num_interventions=0
        self.last_plan=""
        self.tip=None
        self.logs=deque(maxlen=50)
        self.serial=0
        self.hot={}
        self.risk=0.
        self.forecast=None
        self.monitor=None
        self.use_prediction=False
        self.status_color=""
        self.held=False
        self.trajectories=[]
        self.log("准备","仿真就绪", "system")
        self.nstep=int(round(DT/model.opt.timestep))
        assert abs(self.nstep*model.opt.timestep-DT)<1.e-6

    @property
    def clock(self):
        return self.frame*DT

    def log(self,title,detail="",style="agent"):
        self.serial+=1
        self.logs.append([self.serial,self.frame,title,detail,style])

    def strategy(self,label,text):
        if label!=self.last_plan:
            self.last_plan=label
            self.log(label,text)

    def intervene(self,title,detail="",style="alert",ticks=75):
        self.num_interventions+=1
        self.alert=title
        self.alert_until=self.frame+ticks
        self.log(title,detail,style)

    def end(self,ok,title,note=""):
        if self.terminal:
            return
        self.terminal="success" if ok else "miss"
        self.headline=title
        self.note=note
        self.log(title,note,"ok" if ok else "alert")
        if ok:self.progress=1.

    def control(self,action,value=None):
        if action=="keys":
            self.keys=set(value)

    def update(self):
        raise NotImplementedError

    def advance(self):
        if not self.terminal:
            self.update()
            self.frame+=1
            mj.mj_fwdPosition(self.m,self.d)
            if self.monitor is not None:
                self.monitor.step(self)
            if not np.isfinite(self.d.qpos).all():
                raise FloatingPointError("non-finite configuration")
        return self.terminal

    def state(self):
        return {}

    def poses(self):
        return np.hstack((self.d.xpos[1:],self.d.xquat[1:])).round(6).ravel().tolist()

    def packet(self,*,log_since=0):
        out=dict(f=self.frame,t=round(self.clock,3),pose=self.poses(),stage=int(self.step_id),
                 label=self.headline,note=self.note,result=self.terminal,p=round(clamp(float(self.progress),0,1),4),
                 tip=point(self.tip) if self.tip is not None else None,
                 alert=self.alert if self.frame<self.alert_until and not self.terminal else "",
                 intervened=self.num_interventions,plan=self.last_plan,mode=self.mode,
                 risk=round(float(self.risk),3),log=[r for r in self.logs if r[0]>log_since])
        if self.monitor is not None:
            out["forecast"]=self.monitor.packet()
        out.update(self.state())
        return out

    def details(self):
        return dict(id=self.scene,title=self.title,camera=self.camera,steps=self.steps,
                    seed=self.seed,agents=self.agents,dist=self.dist,trail=self.trail,
                    markings=list(self.markings),nb=self.m.nbody,dt=DT)
