"""G1 upper body with two articulated five-finger tools and a sprung, 88-key instrument."""
from __future__ import annotations
from functools import lru_cache
import math
import numpy as np
import mujoco as mj

from .common import (vec, elem, body, shape, cyl, box, xml_model, INK, WHITE, CERAMIC, STEEL, METAL, GREEN,
                     ORANGE, CYAN, WOOD, CREAM, rgba)
from .locomotion import locomotion_xml

WHITE_KEYS=tuple(n for n in range(21,109) if n%12 in (0,2,4,5,7,9,11))
FINGERS=(48,50,52,53,55,72,74,76,77,79)
WMID=(WHITE_KEYS.index(FINGERS[2])+WHITE_KEYS.index(FINGERS[7]))/2
PITCH=.0235
BOARD=.488
LEVEL=.836
ACTIVE=.036
DARK="152131"
OAK="b57951"
CORAL="ed855b"
CHROME="b0c4ce"


def yt(note):
    if note in WHITE_KEYS:return (WMID-WHITE_KEYS.index(note))*PITCH
    return (yt(note-1)+yt(note+1))*.5


def board(node):
    y0,y1=yt(21),yt(108)
    c=(y0+y1)*.5
    width=y0-y1+.109
    x=BOARD
    z=LEVEL
    box(node,[x+.025,c,z-.063],[.373,width,.069],DARK)
    box(node,[x+.025,c,z-.079],[.388,width+.005,.014],OAK)
    box(node,[x-.157,c,z-.028],[.018,width-.059,.015],"738596")
    for s in (-1,1):
        y=c+s*(width*.5-.021)
        box(node,[x+.029,y,z-.019],[.374,.044,.115],WOOD)
        box(node,[x+.029,y,z+.039],[.366,.038,.005],CREAM)
        box(node,[x-.06,y-s*.07,(z-.097)*.5],[.099,.059,z-.097],DARK)
        box(node,[x+.136,y-s*.07,(z-.097)*.5],[.057,.059,z-.097],DARK)
        box(node,[x+.029,y-s*.07,.033],[.354,.084,.066],OAK)
        for k in range(6):
            box(node,[x+.12,y-s*(.085+k*.016),z+.018],[.121,.009,.005],INK)
    box(node,[x+.114,c,z-.006],[.208,width-.089,.045],"485768")
    box(node,[x+.004,c,z-.003],[.012,width-.089,.017],"a93e41")
    box(node,[x+.086,c,z+.019],[.124,.39,.013],DARK)
    box(node,[x+.084,c,z+.029],[.089,.168,.008],"557f8d")
    for i in range(9):
        box(node,[x+.094,c+.067-i*.017,z+.034],[.016+.012*math.cos(i*1.65),.008,.003],CYAN)
    for i in (-1,1):
        cyl(node,[x+.09,c+.156*i,z+.037],.019,.022,CHROME)
        cyl(node,[x+.09,c+.156*i,z+.049],.016,.003,INK)
        for j in range(4):
            box(node,[x+.061,c+i*(.246+.023*j),z+.022],[.027,.018,.009],CORAL if not j else STEEL)
    # Stage under the performer and the closed piano stand.
    box(node,[.19,0,-.0215],[1.49,1.95,.041], "d3c5ad")
    box(node,[.19,0,-.074],[1.5,1.96,.069], "566676")
    for j in range(14):
        box(node,[-.51+j*.108,0,-.0005],[.0024,1.92,.0007],"c1ad94")
    for i in (-1,1):
        box(node,[.19,.949*i,-.0005],[1.46,.019,.001],"926e58")
    for n in range(21,109):
        white=n in WHITE_KEYS
        length=.150 if white else .086
        top=z if white else z+.011
        h=.018 if white else .011
        key=body(node,f"key{n}",[x,yt(n),top-h*.5],gravcomp=1.)
        elem(key,"joint",name=f"note{n}",type="hinge",axis=[0,-1,0],range=[0,.068 if white else .08],
             limited=True,stiffness=1.71,damping=.026,frictionloss=.00026,armature=.000075,
             solreflimit=[.005,1])
        box(key,[-length*.5,0,0],[length,.0224 if white else .0127,h],WHITE if white else INK,
            mass=.041 if white else .023,name=f"cap{n}",solid=True,contype=2,conaffinity=4,
            solref=[.005,1],friction=[.53,.001,.0001])
        if n in FINGERS:
            box(key,[-.143,0,.0093],[.005,.016,.0006],GREEN if n<60 else CORAL)


def beam(node,start,end,r,color,**kw):
    return elem(node,"geom",type="capsule",fromto=[*start,*end],size=r,rgba=rgba(color),
                contype=0,conaffinity=0,mass=0,**kw)


def attach_hand(root,side):
    left=side=="left"
    name=side+"_wrist_roll_rubber_hand"
    hand=root.find(".//body[@name='"+name+"']")
    for o in hand.findall("geom"):hand.remove(o)
    c=GREEN if left else CORAL
    off=(.1645-.14869)*(1 if left else -1)
    # The inherited inertial represents the wrist, palm, and its actuator housing.
    box(hand,[.047,off*.33,0],[.099,.048,.049],CERAMIC)
    for x in (.024,.084,.103):
        cyl(hand,[x,off*.5,0],.036,.014,INK,euler=[0,math.pi*.5,0])
    cyl(hand,[.097,off*.5,0],.037,.007,c,euler=[0,math.pi*.5,0])
    box(hand,[.139,off,0],[.071,.112,.036],INK)
    box(hand,[.137,off,.012],[.064,.105,.026],CERAMIC)
    box(hand,[.137,off,.026],[.034,.044,.003],c)
    for i in range(5):
        idx=(0 if left else 5)+i
        u=i if left else 4-i
        shift=(.009,.001,-.001,.002,.012)[u]
        y=off+(2-i)*PITCH
        hinge=body(hand,f"finger{idx}",[.169+shift,y,0])
        elem(hinge,"joint",name=f"mcp{idx}",axis=[0,1,0],range=[-.14,.48],limited=True,
             damping=.010,armature=.000074,frictionloss=.00016)
        L=.039-shift*.5
        M=.024-shift*.5
        elem(hinge,"inertial",pos=[L*.5,0,.003],mass=.018,diaginertia=[.000001,.000004,.000004])
        beam(hinge,[0,0,0],[L,0,.009],.0084,CERAMIC)
        cyl(hinge,[0,0,0],.0101,.019,STEEL,euler=[math.pi*.5,0,0])
        cyl(hinge,[.013,0,.008],.004,.006,c)
        knuckle=body(hinge,f"digit{idx}",[L,0,.009])
        elem(knuckle,"joint",name=f"pip{idx}",axis=[0,1,0],range=[-.12,.32],limited=True,
             damping=.006,armature=.000038,frictionloss=.0001)
        elem(knuckle,"inertial",pos=[.021,0,-.012],mass=.012,diaginertia=[.000002,.000003,.000002])
        cyl(knuckle,[0,0,0],.0092,.018,INK,euler=[math.pi*.5,0,0])
        beam(knuckle,[0,0,0],[M,0,-.011],.008,WHITE)
        cyl(knuckle,[M,0,-.011],.0084,.017,STEEL,euler=[math.pi*.5,0,0])
        beam(knuckle,[M,0,-.011],[M+.015,0,-.04],.0075,CERAMIC)
        shape(knuckle,"sphere",[M+.015,0,-.041],.0084,c,solid=True,name=f"pad{idx}",mass=.002,
              contype=4,conaffinity=2,friction=[.53,.002,.0001],solref=[.005,1])
        for prefix,rng in (("mcp",.38),("pip",.19)):
            elem(root.find("actuator"),"motor",name=prefix+str(idx),joint=prefix+str(idx),
                 ctrlrange=[-rng,rng],ctrllimited=True)


@lru_cache(maxsize=2)
def rig(supported=False):
    root=locomotion_xml("g1")
    node=root.find("worldbody")
    node.find("body").set("pos","0 0 .79183")
    for side in ("left","right"):attach_hand(root,side)
    board(node)
    if supported:
        constraints=elem(root,"equality")
        for side in ("left","right"):
            elem(constraints,"weld",body1=side+"_ankle_roll_link",solref=[.006,1],solimp=[.98,.999,.0001])
    return xml_model(root)


class Pianist:
    """Stance and finger PD torques. Key motion is produced solely by contact."""
    def __init__(self,m,d,supported=False):
        self.m,self.d=m,d
        self.drive_q=m.jnt_qposadr[m.actuator_trnid[:,0]]
        self.drive_v=m.jnt_dofadr[m.actuator_trnid[:,0]]
        self.supported=supported
        self.keys=np.array([m.joint(f"note{n}").qposadr[0] for n in range(21,109)])
        self.pads=np.array([m.geom(f"pad{j}").id for j in range(10)])
        self.caps=np.array([m.geom(f"cap{n}").id for n in FINGERS])
        self.target=np.zeros(m.nu)
        self.kp=np.array([650,510,420,660,600,460]*2+[430]+[200,170,120,153,92]*2+[2.85,1.3]*10)
        self.kd=np.array([28,16,14,25,13,11]*2+[15]+[6,5,3.8,4.,1.78]*2+[.022,.012]*10)
        self.touch=np.zeros(10)
        self.feed=np.zeros(m.nu)
        mj.mj_forward(m,d)

    @property
    def values(self):return self.d.qpos[self.keys]

    def advance(self,press):
        d,m=self.d,self.m
        self.target[23::2]=.242*press
        self.target[24::2]=.086*press
        for _ in range(20):
            u=(self.target-d.qpos[self.drive_q])*self.kp-d.qvel[self.drive_v]*self.kd+d.qfrc_bias[self.drive_v]
            if not self.supported:
                # Standing compensation around the ankles. Gravity enters through contacts at the feet.
                u[:12]-=self.feed[:12]
            d.ctrl[:]=u
            mj.mj_step(m,d)
