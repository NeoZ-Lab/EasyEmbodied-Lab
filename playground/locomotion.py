"""50 Hz locomotion policies driving the MuJoCo joint torques at 500 Hz."""
from functools import lru_cache
import time
from xml.etree import ElementTree as ET

import numpy as np
import mujoco as mj
from .common import DEPS, POLICIES, TAU, elem, xml_model

@lru_cache(maxsize=1)
def g1_weights():
    with np.load(POLICIES/"g1.npz",allow_pickle=False) as a:
        return (np.hstack([a["memory.weight_ih_l0"],a["memory.weight_hh_l0"]]),
                a["memory.bias_ih_l0"]+a["memory.bias_hh_l0"],
                a["actor.0.weight"],a["actor.0.bias"],
                a["actor.2.weight"],a["actor.2.bias"])


class G1LSTM:
    def __init__(self):
        self.parameters=g1_weights()
        self.h=np.zeros(64,np.float32)
        self.c=self.h.copy()
        self.buffer=np.zeros(111,np.float32)

    def __call__(self,x):
        W,b,A,a,B,e=self.parameters
        self.buffer[:47]=x
        self.buffer[47:]=self.h
        v=(W@self.buffer+b).reshape(4,64)
        gates=1./(1.+np.exp(-np.clip(v,-40.,40.)))
        self.c=gates[1]*self.c+gates[0]*np.tanh(v[2])
        self.h=gates[3]*np.tanh(self.c)
        y=A@self.h+a
        return B@np.where(y>=0,y,np.expm1(np.minimum(y,0)))+e


def locomotion_xml(robot):
    file=DEPS/"unitree_rl_gym/resources/robots/g1_description"/("g1_12dof.xml" if robot=="g12" else "g1_23dof.xml")
    root=ET.parse(file).getroot()
    compiler=root.find("compiler")
    compiler.set("meshdir",str(file.parent/compiler.get("meshdir",".")))
    for key in list(root.findall("keyframe")):root.remove(key)
    opt=root.find("option")
    if opt is None:opt=elem(root,"option")
    opt.set("timestep","0.002")
    if robot=="g1":
        elem(elem(root,"default"),"joint",armature=.01,damping=.001,frictionloss=.1)
    for geom in root.findall(".//geom[@type='mesh']"):
        if geom.get("group")!="1":geom.set("group","3")
    for existing in root.find("worldbody").findall("geom[@type='plane']"):
        root.find("worldbody").remove(existing)
    elem(root.find("worldbody"),"geom",name="ground",type="plane",size=[8,8,.05],
         friction=[1.,.005,.0001],rgba="0.5 0.6 0.7 1")
    return root


class Walker:
    """Commands are forward, left and yaw rate. No root-state edits during simulation."""
    def __init__(self,robot,model,data):
        self.robot,self.m,self.d=robot,model,data
        self.goal=np.zeros(12)
        self.action=np.zeros(12,dtype=np.float32)
        self.command=np.zeros(3)
        self.time=0.
        self.kp=np.array([100,100,100,150,40,40]*2)
        self.kd=np.array([2,2,2,4,2,2]*2)
        self.home=np.array([-.1,0.,0.,.3,-.2,0.]*2)
        self.net=G1LSTM()
        self.goal[:]=self.home
        data.qpos[7:19]=self.home
        self.arms=np.zeros(11)
        if robot=="g1":
            self.arms[[2,7]]=[.07,-.07]
            self.kpu=np.array([340.,85.,85.,65.,65.,24.,85.,85.,65.,65.,24.])
            self.kdu=np.array([10.,3.,3.,2.,2.,.55,3.,3.,2.,2.,.55])
            data.qpos[19:30]=self.arms
        mj.mj_forward(model,data)

    @property
    def heading(self):
        rot=self.d.xmat[1]
        return float(np.arctan2(rot[3],rot[0]))

    @property
    def upright(self):
        return float(self.d.xmat[1,8])

    def infer(self):
        d=self.d
        rot=d.xmat[1].reshape(3,3)
        delta=d.qpos[7:19]-self.home
        dq=d.qvel[6:18]
        gravity=-rot[2,:]
        a=self.time*TAU/.8
        x=np.concatenate((.25*d.qvel[3:6],gravity,self.command*[2.,2.,.25],
                          delta,.05*dq,self.action,[np.sin(a),np.cos(a)])).astype(np.float32)
        self.action=self.net(x)
        self.goal[:]=self.home+.25*self.action

    def advance(self,cmd):
        d=self.d
        target=np.asarray(cmd,dtype=float)
        for _ in range(2):
            self.command+=np.clip(target-self.command,[-.065,-.055,-.115],[.065,.055,.115])
            for _ in range(10):
                tau=self.kp*(self.goal-d.qpos[7:19])-self.kd*d.qvel[6:18]
                d.ctrl[:12]=tau
                if self.robot=="g1":
                    d.ctrl[12:23]=(self.arms-d.qpos[19:30])*self.kpu-self.kdu*d.qvel[18:29]+d.qfrc_bias[18:29]
                mj.mj_step(self.m,d)
            self.time+=.02
            self.infer()


def test():
    with np.load(POLICIES/"g1.npz") as w:
        net=G1LSTM()
        err=np.abs(np.array([net(x) for x in w["x"]])-w["y"]).max()
        print("G1 parity",err)
        assert err<.0001
    for robot in ("g12","g1"):
        m=xml_model(locomotion_xml(robot))
        d=mj.MjData(m)
        lane=Walker(robot,m,d)
        t=time.monotonic()
        print(robot, "qinit", d.qpos[:3],flush=True)
        for i in range(325):
            target=([0,0,0] if i<25 or i>=250 else
                    [.6,0,0] if i<125 else [.4,0,.52] if i<200 else [.32,0,-.5])
            lane.advance(target)
            if (i+1)%25==0 or lane.upright<.6:
                print(i+1,d.qpos[:3].round(3),round(lane.heading,2),round(lane.upright,2),d.qvel[:3].round(2))
            if lane.upright<.6:break
        print("wall",round(time.monotonic()-t,3),flush=True)

if __name__=="__main__":test()
