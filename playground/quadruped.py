"""MuJoCo-native Go2 velocity actor, compatible with Safe Robotics Lab's WalkSkill 0.2."""
from functools import lru_cache
from xml.etree import ElementTree as ET
import math
import mujoco as mj
import numpy as np

from .common import DEPS, POLICIES, elem, TAU


def go2_xml():
    path=DEPS/"go2_atomic/go2_atomic_skills/assets/go2_mjcf/go2.xml"
    root=ET.parse(path).getroot()
    root.find("compiler").set("meshdir",str(path.parent/"assets"))
    elem(root,"option",integrator="implicitfast",timestep=.005)
    main=root.find("worldbody")
    main.find("body").set("pos","0 0 .33")
    elem(main,"geom",type="plane",name="ground",size=[8,8,.05])
    actuators=elem(root,"actuator")
    for prefix in ("FL","FR","RL","RR"):
        for part in ("hip","thigh","calf"):
            name=f"{prefix}_{part}_joint"
            kp,kd,rot,lim=(40.,2.,.02,45.) if part=="calf" else (20.,1.,.01,23.5)
            root.find(f".//joint[@name='{name}']").set("armature",str(rot))
            elem(actuators,"position",name=prefix+"_"+part,joint=name,kp=kp,kv=kd,
                 forcelimited=True,forcerange=[-lim,lim])
    return root


@lru_cache(maxsize=1)
def velocity_actor():
    with np.load(POLICIES/"go2.npz",allow_pickle=False) as arr:
        mean=arr["mean"]
        inv=1./np.sqrt(arr["var"]+arr["epsilon"])
        mx=float(arr["clip"])
        layers=[(arr[str(i)+".weight"],arr[str(i)+".bias"]) for i in (0,2,4,6)]
    def actor(x):
        a=np.clip((x-mean)*inv,-mx,mx)
        for W,b in layers[:3]:
            a=np.tanh(W@a+b)
        W,b=layers[-1]
        return 3.*np.clip(W@a+b,-1.,1.)
    return actor


class Quadruped:
    def __init__(self,robot,m,d):
        self.m,self.d=m,d
        self.robot=robot
        self.net=velocity_actor()
        self.home=np.array([-.1,.9,-1.8,.1,.9,-1.8]*2,np.float32)
        self.action=np.zeros(12,np.float32)
        self.command=np.zeros(3,np.float32)
        self.cycles=0
        self.goal=self.home.copy()
        self.x=np.zeros(47,np.float32)
        d.qpos[7:19]=self.home
        d.ctrl[:12]=self.home
        mj.mj_forward(m,d)

    @property
    def heading(self):
        return float(math.atan2(self.d.xmat[1,3],self.d.xmat[1,0]))

    @property
    def upright(self):return float(self.d.xmat[1,8])

    def advance(self,cmd):
        d=self.d
        target=np.asarray(cmd)
        for _ in range(2):
            self.command+=np.clip(target-self.command,[-.074,-.064,-.127],[.074,.064,.127])
            angle=self.cycles*TAU/30.
            self.x[:3]=d.qvel[3:6]
            self.x[3:6]=-d.xmat[1,6:9]
            self.x[6:9]=self.command
            self.x[9:11]=[math.sin(angle),math.cos(angle)] if self.command@self.command>=.01 else [0.,0.]
            self.x[11:23]=d.qpos[7:19]-self.home
            self.x[23:35]=d.qvel[6:18]
            self.x[35:]=self.action
            self.action=self.net(self.x)
            self.goal[:]=self.home+.25*self.action
            d.ctrl[:12]=self.goal
            mj.mj_step(self.m,d,nstep=4)
            self.cycles+=1
