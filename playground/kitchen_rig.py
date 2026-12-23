"""Mobile kitchen apparatus. The right wrist carries a custom two-axis parallel gripper."""
from functools import lru_cache
import math

import mujoco as mj
import numpy as np

from .common import (vec,elem,body,box,cyl,shape,blend,clamp,xml_model,INK,STEEL,METAL,CERAMIC,WHITE,
                     GREEN,CYAN,ORANGE,BLUE,WOOD,CREAM)
from .locomotion import locomotion_xml,Walker

STATION=1.56
WORK=.855
SIDE=.844
LENGTH=.27
STOCK=vec(STATION+.382,-.163,WORK+.058)
PLACEMENT=vec(STATION+.291,-.404,SIDE+.058)
SLIDE_X=STATION+.296
SLIDE_Y=.112
KNOB=vec(SLIDE_X-.059,SLIDE_Y-.213,1.075)
COLOR="ed6943"
MINT="c9d8d2"


def gripper(root):
    a=root.find("actuator")
    node=root.find(".//body[@name='right_wrist_roll_rubber_hand']")
    for geo in node.findall("geom"):node.remove(geo)
    for x,rad,tint in ((.015,.036,CERAMIC),(.04,.035,INK),(.05,.034,CYAN)):
        cyl(node,[x,0,0],rad,.028 if x<.04 else .01,tint,euler=[0,math.pi/2,0])
    link=body(node,"servo_mount",[.056,0,0])
    elem(link,"joint",name="servo_pitch",range=[-1.62,1.62],axis=[0,1,0],
         armature=.008,damping=.15,frictionloss=.01,actuatorfrcrange=[-16,16])
    elem(link,"inertial",pos=[.006,0,0],mass=.042,diaginertia=[.000038]*3)
    cyl(link,[.01,0,0],.026,.063,STEEL,euler=[math.pi/2,0,0])
    elem(a,"motor",joint="servo_pitch",name="servo_pitch")
    palm=body(link,"tongs",[.019,0,0])
    elem(palm,"joint",name="servo_yaw",range=[-1.91,1.91],axis=[0,0,1],
         armature=.006,damping=.09,frictionloss=.01,actuatorfrcrange=[-12,12])
    elem(a,"motor",joint="servo_yaw",name="servo_yaw")
    elem(palm,"inertial",pos=[.029,0,0],mass=.085,diaginertia=[.00015,.00011,.00015])
    cyl(palm,[0,0,0],.022,.05,INK)
    box(palm,[.029,0,0],[.035,.142,.038],CERAMIC,solid=True,mass=0)
    box(palm,[.043,0,0],[.01,.142,.025],INK)
    box(palm,[.028,0,.02],[.016,.045,.004],GREEN)
    elem(palm,"site",name="pinch",pos=[.112,0,0],size=.003,rgba=[0,0,0,0])
    for i,sign in enumerate((1,-1)):
        b=body(palm,"jaw"+str(i),[0,.009*sign,0])
        name="squeeze"+str(i)
        elem(b,"joint",name=name,type="slide",axis=[0,sign,0],range=[.003,.061],armature=.015,damping=.56,
             frictionloss=.03,limited=True)
        elem(b,"inertial",pos=[.095,0,0],mass=.041,diaginertia=[.000032,.000045,.000041])
        box(b,[.097,0,0],[.103,.013,.036],METAL,solid=True,mass=0)
        box(b,[.111,-sign*.005,0],[.078,.008,.043],INK,name=f"pad{i}",mass=0,solid=True,
            friction=[2.8,.004,.0001],condim=4,solref=[.006,1],solimp=[.97,.997,.0003])
        box(b,[.102,sign*.007,0],[.039,.003,.012],CYAN)
        elem(a,"motor",name=name,joint=name,ctrllimited=True,ctrlrange=[-17.,17.])


def furniture(node):
    x=STATION
    box(node,[x+.24,.04,-.026],[5.76,4.86,.051],"dce3e0")
    for i in range(10):
        box(node,[-.44+i*.53,-.04,.0005],[.004,4.58,.001],MINT)
    for j in range(9):box(node,[x,-2.16+j*.53,.0005],[5.04,.004,.001],MINT)
    box(node,[x+.587,0,.925],[.09,4.66,1.85],"abc2b8")
    # Open upper cabinet and an adjacent work surface, each with physical fixtures.
    box(node,[x+.447,-.025,WORK-.019],[.245,.596,.038],CREAM,solid=True)
    box(node,[x+.55,-.025,1.021],[.027,.596,.34],WOOD,solid=True)
    for y in (-.316,.267):
        box(node,[x+.434,y,1.023],[.236,.017,.39],WOOD,solid=True)
    box(node,[x+.434,-.025,1.213],[.255,.596,.022],CREAM,solid=True)
    box(node,[x+.302,-.025,1.188],[.024,.592,.021],STEEL)
    box(node,[x+.421,-.029,.414],[.29,.57,.823],MINT,solid=True)
    for y in (-.167,.116):
        box(node,[x+.269,y,.439],[.013,.278,.764],"73958b")
        box(node,[x+.253,y,.72],[.022,.123,.018],INK)
    box(node,[x+.396,-.65,SIDE-.024],[.367,.691,.048],WOOD,solid=True)
    box(node,[x+.421,-.65,.403],[.278,.685,.806],MINT,solid=True)
    box(node,[x+.278,-.65,.421],[.02,.669,.75],"65847d")
    box(node,[x+.26,-.65,.71],[.026,.184,.021],INK)
    cyl(node,[*PLACEMENT[:2],SIDE+.001],.080,.002,GREEN)
    cyl(node,[*PLACEMENT[:2],SIDE+.002],.066,.002,"87c9a4")
    panel=body(node,"kitchen_door",[SLIDE_X,SLIDE_Y,1.027])
    elem(panel,"joint",name="slide_shut",type="slide",range=[0,LENGTH],axis=[0,-1,0],
         limited=True,solreflimit=[.008,1.],frictionloss=1.45,damping=9.8,armature=.022)
    box(panel,[0,0,0],[.018,.268,.31],"438478",name="panel",solid=True,mass=.34,group=5)
    for y in (-.108,-.081,-.054,-.027,0.,.027,.054,.081,.108):
        box(panel,[-.009,y,0],[.004,.004,.284],"6ba294")
    # An offset bridge brings the push handle within the right arm workspace.
    for dz in [-.048,.048]:
        box(panel,[-.016,-.159,KNOB[2]-1.027+dz],[.019,.13,.014],STEEL,solid=True,mass=.012)
        box(panel,[-.038,-.213,KNOB[2]-1.027+dz],[.044,.023,.016],STEEL,solid=True,mass=.012)
    box(panel,[-.059,-.213,KNOB[2]-1.027],[.023,.025,.115],INK,solid=True,name="handle",mass=.046,group=5)
    box(panel,[-.072,-.213,KNOB[2]-1.027],[.004,.026,.063],ORANGE)


def cup(node):
    # A lightweight travel mug with flat gripping faces, a lip, and a silicone base.
    b=body(node,"tumbler",STOCK+[0,0,.001])
    elem(b,"freejoint",name="mug")
    elem(b,"inertial",pos=[0,0,-.011],mass=.133,diaginertia=[.00023,.00023,.00013])
    box(b,[0,0,-.003],[.063,.068,.11],COLOR,name="drink",solid=True,group=4,
        mass=0,friction=[1.52,.002,.0002],solref=[.006,1],solimp=[.97,.997,.0003])
    box(b,[0,0,.048],[.071,.077,.009],CREAM,solid=True,name="rim",mass=0)
    cyl(b,[0,0,.053],.035,.006,CREAM)
    cyl(b,[0,0,.0565],.029,.003,"6e4337")
    box(b,[0,0,-.048],[.064,.069,.014],"b95238")
    box(b,[-.032,0,.004],[.003,.022,.024],WHITE)
    cyl(b,[-.034,0,.006],.007,.002,ORANGE,euler=[0,math.pi/2,0])


@lru_cache(maxsize=1)
def counter():
    xml=locomotion_xml("g1")
    xml.find("option").set("cone","elliptic")
    gripper(xml)
    furniture(xml.find("worldbody"))
    cup(xml.find("worldbody"))
    return xml_model(xml)


# Indexing follows the original G1 actuator order with the tool added after the right wrist.
ARM=np.array([12,18,19,20,21,22,23,24])
NEUTRAL=np.zeros(27)
NEUTRAL[[14,19,25,26]]=[.12,-.08,.055,.055]
KP=np.array([650,510,420,660,600,460]*2+[480]+[188,170,120,150,86]+[282,269,173,211,100,70,46,810,810])
KD=np.array([28,16,14,25,13,11]*2+[15]+[6,5,3.8,4.,1.78]+[8,7,4.6,4.3,1.84,1.53,1.13,9.,9.])


class Reach:
    def __init__(self,m,d):
        self.m,self.d=m,d
        self.scratch=mj.MjData(m)
        self.site=m.site("pinch").id
        self.jlo,self.jhi=m.jnt_range[ARM+1].T
        self.target=NEUTRAL.copy()
        self.jac=np.empty((6,m.nv))
        self.blocked=False

    def pd(self):
        d=self.d
        d.ctrl[:]=(self.target-d.qpos[7:34])*KP-d.qvel[6:33]*KD+d.qfrc_bias[6:33]
        if self.blocked:d.ctrl[25:]=(.057-d.qpos[32:34])*KP[-2:]-d.qvel[31:33]*KD[-2:]

    def advance(self):
        for _ in range(20):
            self.pd()
            mj.mj_step(self.m,self.d)

    def stand(self,start,age):
        self.target[:12]=(1.-blend((age+1)/18))*start
        self.advance()

    def solve(self,p,orientation=None,iterations=6):
        """Damped differential IK. Pelvis remains free in the dynamics, read-only here."""
        d=self.scratch
        m=self.m
        d.qpos[:]=self.d.qpos
        q=self.target[ARM].copy()
        R=np.eye(3) if orientation is None else orientation
        beta=.153
        q0=q.copy()
        for _ in range(iterations):
            d.qpos[ARM+7]=q
            mj.mj_kinematics(m,d)
            mj.mj_comPos(m,d)
            pos=d.site_xpos[self.site]
            # mj_kinematics updates body transforms. Compute the tool frame from its parent.
            i=m.site_bodyid[self.site]
            rot=d.xmat[i].reshape(3,3)
            pos[:]=d.xpos[i]+rot@m.site_pos[self.site]
            da=R@rot.T
            error=vec(*(p-pos),beta*.5*(da[2,1]-da[1,2]),beta*.5*(da[0,2]-da[2,0]),beta*.5*(da[1,0]-da[0,1]))
            if float(error@error)<1.e-10:break
            mj.mj_jac(m,d,self.jac[:3],self.jac[3:],pos,i)
            J=self.jac[:,ARM+6]
            J[3:]*=beta
            jac=J.T@np.linalg.solve(J@J.T+.00016*np.eye(6),np.eye(6))
            step=jac@error
            # Minimum-change continuation with a preference for a lightly rotated torso.
            desired=-.003*q
            desired[0]*=8.
            step+=desired-jac@(J@desired)
            q+=np.clip(step,-.106,.106)
            q=np.clip(q,self.jlo+.006,self.jhi-.006)
        self.target[ARM]=q0+np.clip(q-q0,-.104,.104)
        return float(np.linalg.norm(p-pos))

    def position(self):
        return self.d.site_xpos[self.site].copy()

    def move(self,p,gap,angle=0.):
        c,s=np.cos(angle),np.sin(angle)
        R=np.array([[c,-s,0],[s,c,0],[0,0,1.]])
        err=self.solve(p,R)
        self.target[-2:]=gap/2
        self.advance()
        return err


WALK_READY=NEUTRAL.copy()
WALK_READY[[13,16,18,21]]=[.4,-.13,.47,-.16]


def step_in(w,r,frame):
    if frame==0:
        w.arms[:]=WALK_READY[12:23]
        r.target[:]=WALK_READY
        w.d.qpos[32:34]=.055
    xy=w.d.qpos[:2]
    cmd=vec(clamp((STATION-xy[0])*3.,-.24,.46),clamp(-xy[1]*3.5+.02,-.12,.12),
            clamp(-w.heading*2.,-.27,.27))
    if frame<10 or frame>=160:cmd*=0.
    w.advance(cmd)
    return cmd
