"""A passive, four-wheeled cart and a free-base G1 using the same gait network."""
from __future__ import annotations
import math
from collections import deque
from functools import lru_cache

import mujoco as mj
import numpy as np

from .common import (World,elem,body,box,cyl,vec,point,metric,blend,clamp,DT,
                     xml_model,INK,GREEN,ORANGE,STEEL,BLUE,CREAM,WOOD,WHITE,METAL,CERAMIC)
from .locomotion import Walker,locomotion_xml

X0=1.47
GOAL=3.30
BACK=.377
Z=.958
WHEEL=.072
SUN="eea54c"
TEAL="26847e"
RUST="bf6640"
BLUEGRAY="496675"
TASKS=("cart","cart-fast","cart-drag")
MODES=("auto","direct","manual","scaled")
LASER=4.67
RANGE=np.array([0,0,0,0,0,1],np.uint8)


def cart(node):
    # No kinematic guide or motor on the cart. Free body and four passive axles.
    b=body(node,"trolley",[X0,0.,.0006])
    elem(b,"freejoint",name="cart_base")
    box(b,[0,0,.187],[.682,.511,.091],TEAL,name="chassis",solid=True,group=5,mass=3.8)
    box(b,[0,0,.233],[.654,.479,.025],CREAM)
    box(b,[-.074,0,.331],[.36,.398,.173],WOOD,solid=True,mass=.74,name="parcel")
    box(b,[-.074,0,.418],[.36,.043,.003],CREAM)
    box(b,[-.074,-.199,.331],[.168,.002,.092],WHITE)
    for y in np.linspace(-.117,-.034,7):
        box(b,[float(y),-.201,.33],[.005,.002,.041],INK)
    for side in (-1,1):
        y=.223*side
        box(b,[-BACK,y,.558],[.036,.032,.739],METAL,solid=True,mass=.17)
        box(b,[-.333,y,.19],[.122,.043,.046],BLUEGRAY,solid=True,mass=.048)
        for row in (-1,1):
            x=.226*row
            w=body(b,"wheel_%s_%s"%(side,row),[x,.209*side,WHEEL])
            elem(w,"joint",name="axle_%s_%s"%(side,row),type="hinge",limited=False,axis=[0,1,0],
                 damping=.009,armature=.00009,frictionloss=.009)
            cyl(w,[0,0,0],WHEEL,.04,INK,name="wheel_tread_%s_%s"%(side,row),euler=[-math.pi/2,0,0],
                solid=True,friction=[1.,.002,.0001],mass=.165,solref=[.009,1.])
            cyl(w,[0,side*.021,0],.047,.007,CERAMIC,euler=[-math.pi/2,0,0])
            cyl(w,[0,side*.027,0],.019,.007,STEEL,euler=[-math.pi/2,0,0])
            for i in range(3):
                box(w,[.031*math.cos(i*math.tau/3),side*.025,.031*math.sin(i*math.tau/3)],
                    [.013,.002,.007],BLUEGRAY,euler=[0,-i*math.tau/3,0])
    box(b,[-BACK,0,Z],[.048,.596,.155],INK,solid=True,mass=.3,name="push_bar",group=5,
        friction=[.26,.002,.0001],solref=[.012,1.])
    for sign in (-1,1):
        box(b,[-BACK,sign*.136,Z],[.05,.196,.157],SUN)


@lru_cache(maxsize=1)
def garage():
    xml=locomotion_xml("g1")
    node=xml.find("worldbody")
    box(node,[1.92,0,-.055],[7.98,5.28,.107],"d7e2de")
    box(node,[GOAL,0,.002],[1.018,.981,.004],"74c5ab")
    for sign in (-1,1):box(node,[1.8,sign*.536,.002],[4.88,.024,.004],WHITE)
    # Lane markings and scenery have no collision response.
    for y in (-.49,.49):
        for x in np.arange(-.17,4.31,.25):
            box(node,[x,y,.002],[.014,.06,.004],TEAL)
        box(node,[GOAL,y*.86,.005],[.324,.044,.004],WHITE)
    for sign in (-1,1):
        box(node,[GOAL+sign*.503,0,.004],[.02,.985,.003],WHITE)
        for x in (1.13,2.04,2.95,3.86):
            if sign==1:box(node,[x,1.73,.251],[.872,.65,.5],"a8bcba")
            if sign==1:box(node,[x,1.73,.516],[.892,.67,.031],CREAM)
            if sign==1:box(node,[x,1.398,.382],[.093,.014,.027],INK)
            box(node,[x+sign*.422,1.718,.361],[.022,.67,.69],STEEL)
    for i,x in enumerate((1.07,1.4,2.62,2.97,3.32,3.87)):
        h=.216+.043*(i%3)
        box(node,[x,1.694,.532+h/2],[.314,.342,h],WOOD if i%2 else RUST)
        box(node,[x,1.52,.532+h/2],[.032,.007,h],CREAM)
    for x in (-.45,4.38):
        for side in (-1,1):
            cyl(node,[x,side*.74,.202],.058,.396,SUN)
            cyl(node,[x,side*.74,.33],.059,.056,INK)
            cyl(node,[x,side*.74,.03],.105,.05,STEEL)
    box(node,[LASER+.04,0,.157],[.08,.134,.31],BLUEGRAY)
    box(node,[LASER-.001,0,.187],[.01,.109,.028],ORANGE)
    cart(node)
    return xml_model(xml)


class Delivery(World):
    human=True
    title="G1 双手推车入库"
    steps=["伸手","接近","推车","松手","停稳"]
    agents="G1 LSTM · 双臂 PD · 车道测距"
    dist="横推机器人或临时增加车轮阻力，试着把整辆车停在绿色区域。"
    camera=dict(eye=[2.64,-4.67,2.59],look=[1.94,0,.52],radius=9,near=.03,scale=1.54,
                follow=[-.83,-2.65,1.23],close=[1.54,-1.65,1.1],ground=-.11)
    def __init__(self,seed=0,mode="auto",challenge="cart"):
        if type(seed) is not int or not 0<=seed<=9999 or mode not in MODES or challenge not in TASKS:
            raise ValueError("invalid trolley trial")
        super().__init__(garage(),"g1",seed,mode)
        self.challenge=challenge
        self.walker=Walker("g1",self.m,self.d)
        self.chassis=self.m.body("trolley").id
        self.hands=[self.m.body(side+"_wrist_roll_rubber_hand").id for side in ("left","right")]
        self.bar=self.m.geom("push_bar").id
        self.axes=[self.m.joint("axle_%s_%s"%(i,j)).dofadr[0] for i in (-1,1) for j in (-1,1)]
        self.current_cmd=vec(0,0,0)
        self.tip=self.d.qpos[:3].copy()
        self.touch=[False,False]
        self.counter=[0,0]
        self.pole=self.m.geom("chassis").id
        self.do_extend=True
        self.auto_mode=mode if mode!="manual" else "auto"
        self.bump_at=-100
        self.brake_at=-100
        self.force=0.
        self.bumps=0
        self.ranges=deque(maxlen=8)
        self.laser_x=None
        self.speed=0.
        self.stable=0
        self.both=0
        self.tilt=0.
        self.drive=.34 if challenge=="cart" else .45
        if seed:
            self.base[0]+=self.rng.uniform(-.123,.123)
            self.base[1]+=self.rng.uniform(-.037,.037)
            self.drive+=self.rng.uniform(-.033,.033)
            mj.mj_forward(self.m,self.d)
        self.start_x=float(self.base[0])
        self.scheduled=20+round(154*.34/self.drive) if mode=="scaled" else 174
        self.log("目标入库",f"推速 {self.drive:.2f} m/s · 中心线 {GOAL:.2f} m · 左右手都要接触推杆","system")
        self.neutral=self.walker.arms.copy()
        self.extended=np.array([0.,-.91,.16,0.,.86,0.,-.91,-.16,0.,.86,0.])
        self.finish_at=None
        self.release=.179
        self.pushed=0
        self.fallen=False
        self.current_pose=0.

    @property
    def base(self):return self.d.joint("cart_base").qpos

    @property
    def velocity(self):return self.d.joint("cart_base").qvel

    @property
    def yaw(self):
        r=self.d.xmat[self.chassis]
        return math.atan2(r[3],r[0])

    def contacts_now(self):
        self.touch=[False,False]
        for a,b in self.d.contact.geom:
            if a==self.bar or b==self.bar:
                other=self.m.geom_bodyid[b if a==self.bar else a]
                if other in self.hands:self.touch[self.hands.index(other)]=True
        self.counter=[a+int(b) for a,b in zip(self.counter,self.touch)]
        self.both+=int(all(self.touch))
        self.pushed+=int(any(self.touch))


    def details(self):
        return super().details() | dict(geometry="cart")

    def control(self,action,value=None):
        if action=="keys":
            super().control(action,value)
            if self.mode!="manual" and self.keys.intersection("wasdqe"):self.control("manual")
        elif action=="press":
            if self.mode!="manual":self.control("manual")
            self.do_extend=not self.do_extend
            self.log("伸出双手" if self.do_extend else "收回双手","调节双臂姿势")
        elif action=="manual":
            self.mode="manual"
            self.do_extend=self.finish_at is None
            self.finish_at=None
            self.strategy("手动推车","W 推进 · 松开减速 · G 收回或伸开双手")
        elif action=="auto":
            self.keys.clear()
            self.mode=self.auto_mode
            self.strategy("恢复自动推车","按当前位置和原设定继续")
        elif action=="bump" and self.frame-self.bump_at>=9:
            self.force=(1 if self.bumps%2==0 else -1)*55.
            self.bumps+=1
            self.bump_at=self.frame
            self.intervene("侧向推力","对 G1 施加 55 N · 120 ms")
        elif action=="lock" and self.frame-self.brake_at>=23:
            self.brake_at=self.frame
            self.intervene("增大推车阻力","短暂施加与车速相反的力 · 880 ms")

    def sense(self):
        # A fixed optical range finder sees only the cart's front bumper. No qpos for stopping.
        index=np.array([-1],np.int32)
        r=mj.mj_ray(self.m,self.d,vec(LASER,0,.187),vec(-1,0,0),RANGE,0,-1,index)
        if index[0]!=self.pole or r<0:
            self.laser_x=None
            self.ranges.clear()
            self.speed=0.
            return
        self.laser_x=round(LASER-r-.341,3)
        self.ranges.append(self.laser_x)
        if len(self.ranges)>1:
            self.speed=(self.laser_x-self.ranges[0])/((len(self.ranges)-1)*DT)
        self.release=max(.055,.83*self.speed-.065)

    def drive_cart(self):
        self.sense()
        w=self.walker
        if self.mode=="manual":
            k=self.keys
            self.current_pose=clamp(self.current_pose+(.052 if self.do_extend else -.052),0.,1.)
            self.headline="手动推车" if self.do_extend else "手动移步 · 已收手"
            self.note="按住 W 前进，接近绿色区时提前松开。按 G 切换双手姿势。"
            return vec(self.drive*("w" in k)-.29*("s" in k),.19*(("q" in k)-("e" in k)),.58*(("a" in k)-("d" in k)))
        timed=self.mode in ("direct","scaled")
        if self.finish_at is None:
            done=self.frame>=self.scheduled if timed else self.laser_x is None or self.laser_x+self.release>=GOAL
            if done:
                self.finish_at=self.frame
                if timed:detail=f"按预定的 {self.scheduled*DT:.2f} 秒收手"
                elif self.laser_x is not None:detail=f"测得 {self.speed:.2f} m/s · 预留 {self.release:.2f} m 滑行距离"
                else:detail="车辆偏离测距束，停止前进"
                self.log("停止推车",detail,"system")
        age=self.frame-self.finish_at if self.finish_at is not None else -1
        target=blend((self.frame-10)/21)*(1-blend(age/23))
        self.current_pose+=clamp(target-self.current_pose,-.09,.09)
        vx=self.drive if self.frame>=20 and age<0 else 0.
        if 0<=age<15:vx=-.12
        vy=clamp(-1.35*self.d.qpos[1],-.1,.1)
        if age>=0:
            self.headline="收回双手" if age<22 else "确认停车位置"
            self.note="车轮无电机，放手后靠阻力减速。"
        elif not self.pushed:
            self.headline="伸手接近推杆"
            self.note="沿车道中心行走，直到双手碰到横杆。"
        else:
            self.headline="定时推进" if timed else "根据测距调整收手时机"
            self.note=(f"到 {self.scheduled*DT:.2f} s 收手，忽略当前车速。" if timed else
                       f"车道测速 {self.speed:.2f} m/s · 预留 {self.release:.2f} m")
        return vec(vx,vy,clamp(-1.8*w.heading,-.28,.28))

    def parked(self):
        # All four corners of the load deck inside the target, within docking tolerance.
        r=self.d.xmat[self.chassis].reshape(3,3)[:2,:2]
        spans=np.abs(r)@vec(.341,.2555)
        return bool(abs(self.base[0]-GOAL)+spans[0]<.509 and abs(self.base[1])+spans[1]<.4905 and
                    abs(self.yaw)<.27 and np.linalg.norm(self.velocity[:2])<.037)

    def update(self):
        w=self.walker
        if self.challenge=="cart-drag" and self.frame==100:self.control("lock")
        self.current_cmd=self.drive_cart()
        w.arms[:]=self.neutral+self.current_pose*(self.extended-self.neutral)
        self.d.xfrc_applied[1,1]=self.force if self.frame-self.bump_at<3 else 0.
        self.d.xfrc_applied[self.chassis,0]=-clamp(self.velocity[0]*65.,-21.,21.) if self.frame-self.brake_at<22 else 0.
        prev=self.counter.copy()
        w.advance(self.current_cmd)
        self.tip=self.d.qpos[:3].copy()
        self.tilt=max(self.tilt,math.degrees(math.acos(clamp(w.upright,-1.,1.))))
        self.contacts_now()
        if all(self.counter) and not all(prev):
            self.log("双手接触过推杆","推车自由滚动，双手随步态间歇施力","ok")
        self.progress=.1+.72*clamp((self.base[0]-self.start_x)/(GOAL-self.start_x),0.,1.)
        self.risk=clamp(max(3.*(1.-w.upright),abs(self.base[1])*4.),0.,1.)
        self.step_id=(0 if self.frame<20 else 1 if not self.pushed else 2 if self.current_pose>.96 else
                      3 if self.current_pose>.05 else 4)
        valid=self.parked() and w.upright>.92 and all(self.counter) and not any(self.touch)
        self.stable=self.stable+1 if valid else 0
        if w.upright<.71 or self.tip[2]<.49:
            self.fallen=True
            self.end(False,"失去平衡","换用较小推力，或减速后再转向")
        elif (self.finish_at is not None and self.frame-self.finish_at>=72) or (self.mode=="manual" and self.stable>=25):
            offset=self.base[0]-GOAL
            self.end(self.stable>=12,"推车入库" if self.stable>=12 else "未能稳稳停入库位",
                     f"纵向偏差 {offset*100:+.1f} cm · 双手同时接触 {self.both} 帧 · 最大倾角 {self.tilt:.1f}°")
        elif self.frame>=(2000 if self.mode=="manual" else 410):
            self.end(False,"推车超时","未达到停车条件，重试时可先对齐车把")

    def state(self):
        return dict(metrics=[metric("距中心",f"{GOAL-self.base[0]:+.2f}","m"),
                             metric("车速",f"{self.velocity[0]:.2f}","m/s"),
                             metric("双手同触",self.both,"帧"),metric("最大倾角",f"{self.tilt:.1f}","°")],
                    cart=dict(p=point(self.base[:2]),yaw=round(self.yaw,4),speed=round(float(self.velocity[0]),4),
                              release=round(float(self.release),3),front=self.laser_x,contact=self.touch,
                              hands=self.counter,stop=self.finish_at,goal=GOAL,stable=self.stable,arms=self.do_extend),
                    yaw=round(self.walker.heading,3),route=[],ray=None,press=all(self.counter),
                    arrived=self.parked(),gate=False,canBlock=False,canScan=False,standing=not self.fallen)
