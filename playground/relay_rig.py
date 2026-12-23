"""Shared rigid-body world with two floating robots, a treadle, a gate and a latch."""
from functools import lru_cache
from pathlib import Path
import math
import numpy as np
import mujoco as mj

from .common import (vec, clamp, TAU, elem, box, cyl, body, xml_model, WHITE, ORANGE,
                     GREEN, METAL, BLUE, INK, WOOD, CERAMIC, STEEL)
from .legs import panel,plant,FINISH
from .locomotion import locomotion_xml,Walker
from .quadruped import go2_xml,velocity_actor

LANE=1.68
DOOR=3.11
TREADLE=1.42
HEIGHT=1.997
DOGQ=30
DOGV=29
DOGA=23


def fixture(node,actuator):
    box(node,[2.73,.83,-.045],[9.37,5.018,.089],"dee6e3")
    for i in range(11):
        box(node,[-1.021+i*.828,.83,.0006],[.0025,4.98,.001],"b2c7c1")
    for i in range(6):
        box(node,[2.73,-1.668+i*.836,.0007],[9.18,.003,.001],"b2c7c1")
    for y,hue in [(0,BLUE),(LANE,GREEN)]:
        for side in (-1,1):
            box(node,[2.832,y+side*.574,.001],[8.287,.018,.0015],hue)
        for x in (0.,2.275,4.48):
            for k in (-1,1):
                box(node,[x,y+.058*k,.002],[.19,.029,.001],hue,euler=[0,0,k*-.72])
    cyl(node,[FINISH,LANE,.004],.428,.003,GREEN)
    cyl(node,[FINISH,LANE,.006],.373,.003,"aacfc5")
    cyl(node,[FINISH,0,.003],.354,.002,"b1c7e3")
    for k in (-1,1):box(node,[FINISH,LANE+.085*k,.01],[.32,.056,.002],GREEN)
    for x in (-.97,2.23,3.95,6.62):
        plant(node,[x,3.314,0],.94)
    for i in range(7):
        x=-.42+i*1.109
        h=.416 if i%3 else .585
        box(node,[x,3.023,h/2],[1.045,.414,h],"9eb7b2",solid=True)
        box(node,[x,3.023,h+.027],[1.065,.429,.054],WOOD)
        box(node,[x,2.817,h-.107],[.22,.042,.03],INK)
    # Physical twelve-millimetre spring travel. Only robot contacts press the plate.
    plate=body(node,"treadle",[TREADLE,LANE,.016],gravcomp=1.)
    elem(plate,"joint",name="plate_travel",type="slide",range=[0,.012],axis=[0,0,-1],
         limited=True,damping=108.,stiffness=12800.,solreflimit=[.008,1.])
    box(plate,[0,0,0],[1.004,.973,.006],GREEN,mass=1.3,solid=True,
        contype=2,conaffinity=0,name="treadle_face",friction=[1.1,.004,.0001])
    box(plate,[0,0,.003],[.918,.889,.001],"91cab7")
    for y in (-.33,.33):
        for i in range(-3,4):
            box(plate,[.115*i,y,.005],[.039,.108,.001],GREEN,euler=[0,0,.41])
    cyl(plate,[0,0,.005],.189,.001,GREEN)
    for sign in (-1,1):box(plate,[0,.045*sign,.006],[.212,.036,.001],WHITE)
    # Both lanes use a single sliding body. Collisions are physical throughout.
    for y in (-.79,LANE+.79):
        box(node,[DOOR,y,1.121],[.165,.152,2.242],STEEL,solid=True)
        box(node,[DOOR,y,.092],[.27,.22,.184],INK)
        for height in (.71,1.6,2.057):
            box(node,[DOOR,y,height],[.175,.165,.071],ORANGE)
    box(node,[DOOR,LANE/2,2.192],[.188,3.448,.166],INK)
    for y in (0.,LANE):
        box(node,[DOOR-.101,y,2.196],[.019,.66,.045],WHITE)
    lift=body(node,"roller",[DOOR,LANE/2,0.],gravcomp=1.)
    elem(lift,"joint",name="raise_gate",type="slide",axis=[0,0,1],range=[0,HEIGHT],limited=True,
         damping=9.,solreflimit=[.009,1.])
    box(lift,[0,0,.565],[.062,3.08,1.126],"528c84",alpha=.36,solid=True,mass=6.,name="boundary")
    for height in (.081,.511,1.066):
        box(lift,[0,0,height],[.084,3.073,.108],INK if height==.081 else "467f79")
    for j in range(17):
        box(lift,[0,(j-8)*.173,.081],[.085,.079,.109],"ffc36d",euler=[.42,0,0])
    for j in range(7):box(lift,[0,(j-3)*.456,.591],[.077,.017,.966],"467f79")
    elem(actuator,"position",name="door_drive",joint="raise_gate",kp=422.,kv=82.,
         forcelimited=True,forcerange=[-162.,162.],ctrllimited=True,ctrlrange=[0,HEIGHT])
    panel(node)


@lru_cache(maxsize=1)
def world():
    main=locomotion_xml("g1")
    mini=go2_xml()
    main.find("option").set("integrator","implicitfast")
    mini.find(".//freejoint").set("name","dog_base")
    base=mini.find("worldbody/body")
    base.set("pos",f"0 {LANE} .33")
    # The G1's root-level joint defaults must not change Go2's dynamics.
    elem(mini.find("default/default"),"joint",damping=0,frictionloss=0,armature=0)
    for item in mini.find("asset"):
        if item.get("file"):
            item.set("file",str(Path(mini.find("compiler").get("meshdir"))/item.get("file")))
        main.find("asset").append(item)
    main.find("default").append(mini.find("default/default"))
    node=main.find("worldbody")
    node.append(base)
    for a in mini.find("actuator"):main.find("actuator").append(a)
    fixture(node,main.find("actuator"))
    eq=elem(main,"equality")
    elem(eq,"joint",name="relay_lock",joint1="panel_press",polycoef=[0,0,0,0,0],
         active=False,solref=[.004,1.],solimp=[.998,.999,.001])
    m=xml_model(main)
    assert (m.joint("dog_base").qposadr[0]==DOGQ and m.joint("dog_base").dofadr[0]==DOGV
            and m.actuator("FL_hip").id==DOGA and m.actuator("door_drive").id==35)
    # Exclude ground-plate contact but let every Go2 collider depress the plate.
    for i in range(m.ngeom):
        if m.body_rootid[m.geom_bodyid[i]]==m.body("base_link").id and m.geom_conaffinity[i]:
            m.geom_conaffinity[i]|=2
            m.body_conaffinity[m.geom_bodyid[i]]|=2
    return m


class DoubleWalker:
    """Both policies run at 50 Hz and both robots advance in each 2 ms physics step."""
    def __init__(self,m,d):
        self.id=m.body("base_link").id
        self.home=np.array([-.1,.9,-1.8,.1,.9,-1.8]*2,np.float32)
        self.command=np.zeros(3,np.float32)
        self.u=np.zeros(12,np.float32)
        self.x=np.zeros(47,np.float32)
        self.period=0
        d.qpos[DOGQ+7:DOGQ+19]=self.home
        d.ctrl[DOGA:DOGA+12]=self.home
        mj.mj_forward(m,d)

    def heading(self,d):
        return math.atan2(d.xmat[self.id,3],d.xmat[self.id,0])

    def step(self,w,cmd,puppy):
        m,d=w.m,w.d
        h=w.walker
        for _ in range(2):
            self.command+=np.clip(puppy-self.command,[-.074,-.064,-.127],[.074,.064,.127])
            a=self.period*TAU/30.
            self.x[:3]=d.qvel[DOGV+3:DOGV+6]
            self.x[3:6]=-d.xmat[self.id,6:9]
            self.x[6:9]=self.command
            self.x[9:11]=[math.sin(a),math.cos(a)] if self.command@self.command>=.01 else [0.,0.]
            self.x[11:23]=d.qpos[DOGQ+7:DOGQ+19]-self.home
            self.x[23:35]=d.qvel[DOGV+6:DOGV+18]
            self.x[35:]=self.u
            self.u=velocity_actor()(self.x)
            d.ctrl[DOGA:DOGA+12]=self.home+.25*self.u
            h.command+=np.clip(cmd-h.command,[-.065,-.055,-.115],[.065,.055,.115])
            for _ in range(10):
                d.ctrl[:12]=h.kp*(h.goal-d.qpos[7:19])-h.kd*d.qvel[6:18]
                d.ctrl[12:23]=(h.arms-d.qpos[19:30])*h.kpu-h.kdu*d.qvel[18:29]+d.qfrc_bias[18:29]
                mj.mj_step(m,d)
            self.period+=1
            h.time+=.02
            h.infer()
