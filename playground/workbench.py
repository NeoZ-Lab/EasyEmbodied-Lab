"""Physical workstations shared by manipulation and the continuous tidy-up episode."""
from __future__ import annotations
from functools import lru_cache
import math
from xml.etree import ElementTree as ET

import numpy as np
import mujoco as mj
from .common import (DEPS, elem, shape, body, box, cyl, vec, xml_model, INK, GREEN,
                     CYAN, ORANGE, STEEL, BLUE, CREAM, WOOD, WHITE, METAL, CERAMIC)

REST=vec(.395,.0,.366)
DRAW=vec(.482,.227,.159)
SWITCH=vec(.376,.003,.093)
COASTER=vec(.39,-.217,.006)
SHELF=.022
MUG_R=.030
MUG_H=.089
MUG=vec(.576,.204,SHELF+.006+MUG_H*.5)
OPEN_DIST=.138
CLOSE_DIST=.185
PRESS_DIST=.013
DOWN=np.diag([1.,-1.,-1.])
TCP_LENGTH=.103
HONEY="d6aa7a"
MID="386780"
RASPBERRY="e16951"
PINK="ffd09d"


def slider(house):
    return vec(.423,.008,.176) if house else vec(.501,-.323,.176)


def bench(node):
    box(node,[.301,0,-.042],[1.174,1.108,.082],HONEY)
    box(node,[.301,0,-.016],[1.184,1.116,.032],"eed6ae",solid=True,name="desk",friction=[1.14,.001,.0001])
    box(node,[.301,0,-.089],[1.127,1.062,.024],INK)
    for x in [-.174,.795]:
        for y in [-.467,.467]:
            box(node,[x,y,-.398],[.07,.07,.61],STEEL)
            box(node,[x,y,-.71],[.076,.076,.052],INK)
    # Aluminium base and corner registration marks.
    cyl(node,[0,0,.0004],.13,.0008,"99a9ae")
    cyl(node,[0,0,.001],.12,.001,INK)
    for i in range(8):
        a=i*math.pi/4
        cyl(node,[.106*math.cos(a),.106*math.sin(a),.003],.006,.004,WHITE)
    for x in [.166,.758]:
        for y in [-.449,.449]:
            box(node,[x,y,.0008],[.04,.005,.001],WHITE)
            box(node,[x,y,.0008],[.005,.04,.001],WHITE)
    for j in range(15):
        y=(j-7)*.057
        box(node,[.842,y,.0008],[.018 if j%2 else .033,.004,.001],WOOD)
    # Equipment stand far outside the arm's working envelope.
    for i in range(3):
        box(node,[-.139,.357,.014+.028*i],[.192,.228,.028],[MID,CREAM,'77b7a7'][i],euler=[0,0,.085*(i-1)])
        box(node,[-.139,.357,.012+.028*i],[.194,.224,.018],WHITE,euler=[0,0,.085*(i-1)])
    cyl(node,[-.154,-.408,.056],.061,.112,"ebf1e5")
    cyl(node,[-.154,-.408,.106],.064,.019,"bcc3ad")
    for j in range(7):
        a=j*2.38
        shape(node,"ellipsoid",[-.154+.04*math.sin(a),-.408+.04*math.cos(a),.149+.012*(j%3)],
              [.017,.031,.088 if j%2 else .064],["387a63","529783","41987c","73b597"][j%4],
              euler=[-.63*math.cos(a),.63*math.sin(a),a])


def drawer(node):
    x,y,z=DRAW
    # Skeleton frame with an open top. All movable parts are one sliding rigid body.
    box(node,[x+.153,y,.014],[.29,.265,.028],MID,solid=True)
    for side in (-1,1):
        box(node,[x+.167,y+.115*side,.08],[.268,.018,.146],MID,solid=True)
    box(node,[x+.29,y,.08],[.025,.255,.15],MID,solid=True)
    box(node,[x+.178,y,.161],[.257,.261,.018],"8baaba",solid=True)
    b=body(node,"drawer_block",DRAW)
    elem(b,"joint",name="drawer",type="slide",axis=[-1,0,0],range=[0,OPEN_DIST],
         damping=5.,frictionloss=1.22,solreflimit=[.007,1])
    box(b,[.029,0,-.075],[.024,.207,.108],"ebefea",mass=.243,solid=True,name="drawer_front")
    box(b,[.142,0,-.117],[.22,.196,.014],CREAM,mass=.112,solid=True)
    for sign in (-1,1):
        box(b,[.14,.094*sign,-.086],[.22,.009,.064],WOOD,mass=.043,solid=True)
    box(b,[.013,0,-.037],[.044,.044,.034],INK,mass=.032,solid=True)
    # A raised lip permits a purely contact-based pull with closed fingers.
    box(b,[0,0,.0],[.022,.104,.061],GREEN,mass=.042,solid=True,name="drawer_tab")
    box(b,[-.012,0,.003],[.003,.052,.009],WHITE)
    for i in range(3):
        box(b,[.087,.05*(i-1),-.099],[.069,.032,.021],[PINK,GREEN,ORANGE][i])


def cabinet(node,house):
    x,y,z=slider(house)
    # The aperture remains open at the top so a downward grasp can access the shelf.
    xx=x+.202
    yy=y+CLOSE_DIST*.5
    box(node,[xx,yy,.011],[.30,.42,SHELF],WOOD,solid=True,name="shelf")
    box(node,[xx+.139,yy,.105],[.022,.423,.21],"947961",solid=True)
    for sign in (-1,1):
        box(node,[xx,yy+.211*sign,.064 if house else .107],[.295,.022,.128 if house else .214],HONEY,solid=True)
    box(node,[xx,yy-.187,.184],[.3,.012,.019],HONEY)
    box(node,[x+.068,yy,.013],[.038,.433,.015],INK)
    # Stationary half is set behind the sliding door.
    box(node,[x+.111,y,.082],[.019,.179,.145],"ccd5c7",solid=True)
    for j in range(5):
        box(node,[x+.10,y+(j-2)*.033,.083],[.005,.022,.116],CERAMIC)
    for j in range(3):
        cyl(node,[xx+.024,y+(j-1)*.049,.062],.019,.084,[ORANGE,BLUE,GREEN][j])
        cyl(node,[xx+.024,y+(j-1)*.049,.105],.02,.011,INK)
    if not house:
        for i in range(3):
            box(node,[xx,y+.147+i*.044,.076],[.133,.035,.11],[GREEN,PINK,MID][i])
            box(node,[xx-.068,y+.147+i*.044,.093],[.002,.018,.025],WHITE)
    b=body(node,"door_block",[x,y,z])
    elem(b,"joint",name="door",type="slide",axis=[0,1,0],range=[0,CLOSE_DIST],
         damping=6.,frictionloss=1.47,solreflimit=[.007,1])
    box(b,[.067,0,-.071],[.026,.181,.148],"629b91",mass=.313,solid=True,name="cabinet_panel")
    for j in (-1,1):
        box(b,[.052,.076*j,-.071],[.005,.006,.146],"397e73")
    box(b,[.035,0,-.026],[.065,.025,.025],INK,mass=.035,solid=True)
    box(b,[0,0,.005],[.034,.024,.082],ORANGE,mass=.053,solid=True,name="door_tab")
    box(b,[-.018,0,.007],[.003,.015,.05],PINK)


def button(node):
    x,y,z=SWITCH
    box(node,[x,y,.025],[.141,.123,.05],INK,solid=True)
    cyl(node,[x,y,.054],.054,.021,METAL,solid=True)
    plunger=body(node,"button_body",SWITCH)
    elem(plunger,"joint",name="switch",type="slide",axis=[0,0,-1],range=[0,.022],damping=2.3,
         stiffness=282.,frictionloss=.24,solreflimit=[.006,1])
    cyl(plunger,[0,0,-.009],.039,.018,ORANGE,name="switch_cap",mass=.036,solid=True)
    cyl(plunger,[0,0,.0004],.027,.001,"ffb266")
    for i in range(2):
        box(plunger,[0,0,.001],[.026 if i else .005,.005 if i else .026,.001],WHITE)


def vessel(node):
    # A manually movable tray can slide the cup between localization and grasp.
    tray=body(node,"tray",[.593,.195,SHELF+.003])
    elem(tray,"joint",name="tray_y",type="slide",axis=[0,1,0],range=[-.034,.034],
         damping=7.,frictionloss=.43,solreflimit=[.018,1])
    box(tray,[0,0,0],[.158,.143,.006],"b9ae8e",name="tray_top",mass=.43,solid=True,
        friction=[1.2,.002,.0002],solref=[.006,1])
    for sign in (-1,1):
        box(tray,[0,.066*sign,.0031],[.145,.003,.0003],WHITE)
    # A convex contact hull, an open visual shell, and a rigid side handle.
    b=body(node,"cup",MUG)
    elem(b,"freejoint",name="cup_free")
    cyl(b,[0,0,0],MUG_R,MUG_H,CYAN,mass=.097,solid=True,name="mug",group=4,friction=[1.65,.007,.00015],
        condim=6,solref=[.006,1],solimp=[.94,.99,.001],priority=2)
    for j in range(24):
        a=math.tau*j/24
        x=.029*math.cos(a)
        y=.029*math.sin(a)
        box(b,[x,y,0],[.003,.0081,MUG_H],GREEN,euler=[0,0,a])
        box(b,[x,y,MUG_H*.5],[.004,.0081,.005],WHITE,euler=[0,0,a])
    cyl(b,[0,0,-.041],MUG_R,.006,GREEN)
    cyl(b,[0,0,-.036],.028,.007,"6dc9b4")
    for i in (-1,1):
        box(b,[.043,0,.023*i],[.027,.009,.008],GREEN,solid=True,mass=.003)
    box(b,[.054,0,0],[.009,.009,.043],GREEN,solid=True,mass=.003)
    box(b,[-.03,0,.003],[.002,.016,.021],WHITE)
    x,y,z=COASTER
    cyl(node,[x,y,z*.5],.083,z,"955f44",solid=True,name="coaster")
    cyl(node,[x,y,z+.00045],.076,.0009,"d59161")
    cyl(node,[x,y,z+.001],.067,.0006,CREAM)
    cyl(node,[x,y,z+.0016],.057,.0006,HONEY)


@lru_cache(maxsize=2)
def workcell(house:bool):
    file=DEPS/"menagerie/panda/panda.xml"
    root=ET.parse(file).getroot()
    root.find("compiler").set("meshdir",str(file.parent/"assets"))
    opt=root.find("option")
    opt.set("timestep",".002")
    opt.set("cone","elliptic")
    opt.set("impratio","9")
    root.remove(root.find("keyframe"))
    node=root.find("worldbody")
    hand=node.find(".//body[@name='hand']")
    elem(hand,"site",name="tcp",pos=[0,0,TCP_LENGTH],size=.002)
    for part in ("left_finger","right_finger"):
        for geo in hand.find(f"body[@name='{part}']").findall("geom"):
            if "collision" in geo.get("class",""):
                geo.set("friction","1.7 .006 .0002")
                geo.set("condim","4")
                geo.set("solref",".006 1")
    bench(node)
    cabinet(body(node,'cabinet_base',[0,0,0],mocap=True),house)
    if house:vessel(node)
    else:
        drawer(body(node,'drawer_base',[0,0,0],mocap=True))
        button(body(node,'button_base',[0,0,0],mocap=True))
    return xml_model(root)


class Panda:
    """Damped least squares in a scratch state. Only actuator setpoints drive the live robot."""
    def __init__(self,m,d):
        self.m,self.d=m,d
        self.hand=m.body("hand").id
        self.fingers={m.body("left_finger").id,m.body("right_finger").id}
        self.scratch=mj.MjData(m)
        self.jac=np.zeros((6,m.nv))
        self.damp=np.eye(6)*.00052
        self.lim=m.jnt_range[:7].copy()
        self.q=vec(0.,-.36,0.,-2.21,0.,1.85,math.pi*.25)
        self.desired=REST.copy()
        self.open=1.
        self.solve(REST,30)
        d.qpos[:7]=self.q
        d.qpos[7:9]=.04
        d.ctrl[:7]=self.q
        d.ctrl[7]=255.
        mj.mj_forward(m,d)

    @property
    def tip(self):
        return self.d.site("tcp").xpos

    @property
    def width(self):
        return float(self.d.qpos[7]+self.d.qpos[8])

    def solve(self,target,iterations=6):
        m=self.m
        d=self.scratch
        for _ in range(iterations):
            d.qpos[:7]=self.q
            mj.mj_kinematics(m,d)
            mj.mj_comPos(m,d)
            rot=d.xmat[self.hand].reshape(3,3)
            p=d.xpos[self.hand]+TCP_LENGTH*rot[:,2]
            D=DOWN@rot.T
            err=np.array([target[0]-p[0],target[1]-p[1],target[2]-p[2],
                          .5*(D[2,1]-D[1,2]),.5*(D[0,2]-D[2,0]),.5*(D[1,0]-D[0,1])])
            if err@err<3e-10:break
            mj.mj_jac(m,d,self.jac[:3],self.jac[3:],p,self.hand)
            J=self.jac[:,:7]
            dq=J.T@np.linalg.solve(J@J.T+self.damp,err)
            self.q=np.clip(self.q+np.clip(dq,-.14,.14),self.lim[:,0]+.015,self.lim[:,1]-.015)

    def advance(self,target,gap):
        self.desired=target
        self.open=gap
        self.solve(target)
        d=self.d
        d.ctrl[:7]=self.q
        d.ctrl[7]=255.*gap
        d.qfrc_applied[:7]=d.qfrc_bias[:7]
        mj.mj_step(self.m,d,nstep=20)
