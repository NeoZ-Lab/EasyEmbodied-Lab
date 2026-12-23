"""Go2 and G1 in the same room on the same clock. One robot holds a switch
while the other passes through the gate and latches it from the far side.
"""
from __future__ import annotations
import math
import numpy as np
import mujoco as mj

from .common import World,vec,clamp,blend,metric,point
from .readiness import should_probe
from .relay_rig import DoubleWalker, Walker, world, DOOR, DOGQ, DOGV, FINISH, TREADLE, LANE, HEIGHT

TASKS=("relay","relay-slip","relay-lock","relay-lag")
MODES=("auto","rush","manual","sync","source")
# Same delayed-signal schedule for every policy. Drawn once, independent of observations.
DELAYS=(50,0,1,2,3,4,5,8,12,16,20,26,32,35,38,41,44,47,54,60)
GOAL="Go2 踩下踏板，G1 过门并按下开关，然后两台都到站"
HEAD=("Go2 靠近踏板","保持压力，等待升门","G1 通过闸门","对准并按下开关","Go2 通过闸门","两台机器人在终点停稳")
HINT=("操作 G1 时，Go2 会自动找踏板。","门完全升起前，G1 在等待区减速。",
      "机械踏板松开会关门。光束遮挡时暂停降门。","接触开关并将它压入 9 mm。","开关锁存，离开踏板后仍可通行。",
      "松开按键，让双方在圆环内站稳。")


def drive(p,angle,goal,speed,person=False):
    diff=goal-p
    x=clamp(diff[0]*2.64-(.055 if person else 0.),-.49,speed)
    y=clamp(diff[1]*2.13,-.29,.29)
    return vec(x*math.cos(angle)+y*math.sin(angle),-x*math.sin(angle)+y*math.cos(angle),
               clamp(-2.53*angle,-.87,.87))


class Relay(World):
    title="双机过闸"
    agents="Go2 PPO · G1 LSTM · 触点联锁"
    human=True
    steps=["踩板","开闸","穿过","锁存","放行","会合"]
    camera=dict(eye=[1.037,-6.74,4.29],look=[3.,.834,.76],radius=10.,near=.014,scale=1.5,
                follow=[-1.68,-2.86,1.25],close=[-.815,-1.019,.61],ground=-.08,top=7.51)
    dist="让 Go2 提前离开踏板，或者锁住 G1 的第一次按键。"

    def __init__(self,seed=0,mode="auto",challenge="relay"):
        if type(seed) is not int or not 0<=seed<=9999 or mode not in MODES or challenge not in TASKS:
            raise ValueError("bad relay request")
        super().__init__(world(),"g1",seed,mode)
        self.challenge=challenge
        self.initial_mode="auto" if mode=="manual" else mode
        self.walker=Walker("g1",self.m,self.d)
        self.puppy=DoubleWalker(self.m,self.d)
        if seed:
            for q in (0,DOGQ):
                self.d.qpos[q:q+2]+=self.rng.uniform([-.095,-.062],[.075,.062])
        self.plate=self.m.geom("treadle_face").id
        self.door=self.m.geom("boundary").id
        self.knob=self.m.geom("panel_switch").id
        self.hand=self.m.body("right_wrist_roll_rubber_hand").id
        self.lock=self.m.eq("relay_lock").id
        self.dog_body=self.puppy.id
        self.pilot="go2"
        self.collision=False
        self.hits=0
        self.latch=None
        self.on_pad=False
        self.ever=False
        self.clearance=False
        self.ever_open=False
        self.last_signal=False
        self.beam=False
        self.beam_frames=0
        self.synchronized=False
        self.detected=None
        self.received=None
        self.rejected=False
        self.message_age=None
        self.delay=DELAYS[seed%len(DELAYS)] if challenge=="relay-lag" else seed%4
        self.last_trigger=-100
        self.loss=0
        self.restored=0
        self.released=False
        self.pressure=0.
        self.good=0
        self.settle=0
        self.hand_at=None
        self.request=False
        self.cooldown=-25
        self.attempts=0
        self.peak=0.
        self.button_max=0.
        self.lock_next=challenge=="relay-lock"
        self.distracted=False
        self.back_until=-1
        self.push=-100
        self.push_body=1
        self.push_force=0.
        self.opening=False
        self.fallen=""
        self.both=False
        self.arm_touch=False
        self.current_cmd=vec(0.,0.,0.)
        self.dog_cmd=vec(0.,0.,0.)
        self.plate_goal=vec(TREADLE,LANE)
        self.dog_goal=vec(FINISH,LANE)
        self.goal=vec(FINISH,0.)
        self.wait_goal=vec(DOOR-1.08,0.)
        self.signal_at=None
        self.passed=None
        self.arrival=None
        self.tip=self.d.qpos[:3].copy()
        self.headline=HEAD[0]
        self.note=GOAL
        self.log("双机协作",GOAL,"system")
        mj.mj_forward(self.m,self.d)

    def details(self):
        return super().details()|dict(geometry="relay",objective=GOAL)

    @property
    def robot_xy(self):return self.d.qpos[:2]
    @property
    def dog_xy(self):return self.d.qpos[DOGQ:DOGQ+2]
    @property
    def lift(self):return float(self.d.joint("raise_gate").qpos[0])
    @property
    def plate_drop(self):return float(self.d.joint("plate_travel").qpos[0])

    def control(self,action,value=None):
        if action=="keys":
            super().control(action,value)
            if self.keys.intersection("wasdqe") and self.mode!="manual":self.control("manual")
        elif action=="manual" or action=="switch":
            if action=="switch":
                self.keys.clear()
                self.pilot="go2" if self.pilot=="g1" else "g1"
            self.mode="manual"
            self.log("接管 "+self.pilot.upper(),"另一台保持自动控制","system")
        elif action=="auto":
            self.mode=self.initial_mode
            self.keys.clear()
            self.log("交还自动","重新读取踏板、门和面板状态","system")
        elif action=="press" and self.hand_at is None and self.latch is None:self.request=True
        elif action=="lock" and self.latch is None:
            self.lock_next=True
            if self.hand_at is not None:
                self.d.eq_active[self.lock]=True
                self.lock_next=False
            self.intervene("锁住一次按键","伸手期间弹簧行程受限")
        elif action=="delay" and self.detected is None:
            self.delay=50
            self.intervene("信号迟到","G1 的第一条过门信号将延迟 2 秒")
        elif action=="release" and self.latch is None and self.frame>=self.back_until:
            self.back_until=self.frame+58
            self.distracted=True
            self.intervene("Go2 离开踏板","向后走 2.32 秒，再尝试复位",ticks=42)
        elif action=="bump" and self.frame-self.push>12:
            self.push=self.frame
            dog=self.pilot=="go2"
            self.push_body=self.dog_body if dog else 1
            self.push_force=17. if dog else -27.
            self.intervene("横向推一下 "+self.pilot.upper(),"作用 120 ms",ticks=30)

    def manual(self,g1):
        k=self.keys
        return vec((("w" in k)-("s" in k))*(.63 if g1 else .805),
                   (("q" in k)-("e" in k))*.267,(("a" in k)-("d" in k))*.851)

    def plan_dog(self):
        if self.frame<12:return vec(0.,0.,0.)
        if self.frame<self.back_until:return vec(-.636,0.,0.)
        if self.mode=="manual" and self.pilot=="go2":return self.manual(False)
        depart=self.latch is not None or self.mode=="rush" and self.ever_open or self.mode in ("sync","source") and self.synchronized
        target=self.dog_goal if depart else self.plate_goal
        return drive(self.dog_xy,self.puppy.heading(self.d),target,.811 if depart else .745)

    def plan_g1(self):
        if self.frame<14:return vec(0.,0.,0.)
        p=self.robot_xy
        h=self.walker.heading
        if self.hand_at is not None or (self.request and self.latch is None):
            if self.hand_at is None:
                self.hand_at=self.frame
                self.attempts+=1
                self.peak=0.
                self.arm_touch=False
                self.d.eq_active[self.lock]=self.lock_next
                if self.lock_next:self.intervene("面板按键卡住","等待手离开后解除锁止")
                self.lock_next=False
                self.request=False
                self.good=0
                self.log("G1 伸手",f"第 {self.attempts} 次尝试")
            age=self.frame-self.hand_at
            a=blend(age/17.)*(1.-blend((age-27.)/16.))
            self.walker.arms[6:]=[-1.155*a,-.07-.026*a,0.,(1.12-(self.attempts==2)*.02)*a,0.]
            if age>=44:
                self.hand_at=None
                self.d.eq_active[self.lock]=False
                self.cooldown=self.frame
                if self.latch is None:
                    self.log("按钮未触发","接触不足，调整姿态重试" if self.arm_touch else "尚未触及面板","alert")
            return vec(0.,0.,clamp(-h,-.12,.12))
        if self.mode=="manual" and self.pilot=="g1":return self.manual(True)
        go=self.clearance or p[0]>DOOR-.565 or self.latch is not None or self.mode=="rush" and self.ever_open
        target=self.goal if go else self.wait_goal
        speed=.607 if p[0]<FINISH-.64 else .421
        v=drive(p,h,target,speed,True)
        close=(abs(p[0]-FINISH)<.04 and abs(p[1])<.065 and abs(h)<.124 and np.linalg.norm(self.d.qvel[:2])<.245)
        self.good=self.good+1 if close else 0
        if self.latch is None and self.good>=5 and self.frame-self.cooldown>10 and self.attempts<4:
            self.request=True
        return v

    def readback(self):
        d=self.d
        touching=False
        pressure=0.
        press=False
        impact=False
        force=np.empty(6)
        for index,(i,j) in enumerate(d.contact.geom):
            if self.plate in (i,j):
                other=j if i==self.plate else i
                if self.m.body_rootid[self.m.geom_bodyid[other]]==self.dog_body:
                    touching=True
                    mj.mj_contactForce(self.m,d,index,force)
                    pressure+=max(0.,float(force[0]))
            if self.knob in (i,j) and self.m.geom_bodyid[j if i==self.knob else i]==self.hand:press=True
            if self.door in (i,j):impact=True
        self.pressure=pressure
        if touching and self.plate_drop>.0029:self.last_trigger=self.frame
        now=self.frame-self.last_trigger<3
        if now!=self.on_pad:
            if now:
                self.signal_at=self.frame
                self.log("Go2 再次压住踏板" if self.ever else "Go2 压下踏板",
                         f"弹簧位移 {self.plate_drop*1000:.1f} mm · 受力 {pressure:.0f} N","ok")
                if self.ever and self.latch is None:self.restored+=1
                self.ever=True
            else:
                if self.latch is None:
                    self.loss+=1
                    self.log("踏板压力丢失","重新检查闸门净高","alert")
                else:self.released=True
        self.on_pad=now
        if self.hand_at is not None:
            self.arm_touch|=press
            dist=float(d.joint("panel_press").qpos[0])
            self.peak=max(self.peak,dist)
            self.button_max=max(self.button_max,dist)
            if self.latch is None and press and dist>=.009:
                self.latch=self.frame+1
                self.log("G1 锁定闸门开启",f"右手按下 {dist*1000:.1f} mm，通知 Go2 通过","ok")
        self.clearance=self.lift>1.61 and (self.on_pad or self.latch is not None or self.beam)
        self.ever_open|=self.clearance
        if impact and not self.collision:
            self.hits+=1
            self.log("碰到闸门","本局保留碰撞记录","alert")
        self.collision=impact
        if self.passed is None and self.robot_xy[0]>DOOR+.595:
            self.passed=self.frame+1
            self.log("G1 已通过闸门","下一步需要伸手按键","ok")
        if self.walker.upright<.55 or d.qpos[2]<.44:self.fallen="G1"
        if d.xmat[self.dog_body,8]<.55 or d.qpos[DOGQ+2]<.16:self.fallen="Go2"
        self.both=bool(np.linalg.norm(self.robot_xy-self.goal)<.192 and
                       np.linalg.norm(self.dog_xy-self.dog_goal)<.222 and self.walker.upright>.91 and
                       d.xmat[self.dog_body,8]>.91 and self.hand_at is None and
                       np.linalg.norm(d.qvel[DOGV:DOGV+2])<.23 and np.linalg.norm(d.qvel[:2])<.235)
        self.settle=self.settle+1 if self.both else 0

    def update(self):
        d=self.d
        if self.challenge=="relay-slip" and not self.distracted and self.ever_open and self.robot_xy[0]>.96:
            self.control("release")
        # Independent door interlock. Neither policy can defeat the beam, which
        # keeps the door up only while a body is already crossing an open gate.
        at=any(abs(p[0]-DOOR)<.77 and -.84<p[1]<LANE+.84 for p in (self.robot_xy,self.dog_xy))
        self.beam=bool(at and self.lift>1.685)
        if self.beam and not self.on_pad and self.latch is None and self.opening:self.beam_frames+=1
        if self.detected is None and self.beam and abs(self.robot_xy[0]-DOOR)<.77 and abs(self.robot_xy[1])<.78:
            self.detected=self.frame
            self.log("G1 进入闸口","发送带时间戳的占用信号")
        if self.detected is not None and self.received is None and self.frame>=self.detected+self.delay:
            self.received=self.frame
            self.message_age=self.received-self.detected
            ms=40*self.message_age
            if self.mode in ("sync","source") and self.latch is None:
                self.rejected=bool(self.mode=="source" and should_probe("source",self.message_age))
                if self.rejected:self.log("通行消息已过期",f"消息延迟 {ms} ms，继续踩住踏板直到按键确认","alert")
                else:
                    self.synchronized=True
                    self.log("收到 G1 的过门信号",f"消息延迟 {ms} ms，Go2 开始通行","ok")
        self.opening=self.on_pad or self.latch is not None or self.beam
        d.ctrl[35]=HEIGHT if self.opening else 0.
        d.xfrc_applied[:,1]=0.
        if self.frame-self.push<3:d.xfrc_applied[self.push_body,1]=self.push_force
        self.current_cmd=self.plan_g1()
        self.dog_cmd=self.plan_dog()
        self.puppy.step(self,self.current_cmd,self.dog_cmd)
        self.readback()
        self.step_id=(5 if self.both else 4 if self.latch is not None else 3 if self.passed else
                      2 if self.clearance else 1 if self.on_pad else 0)
        self.headline=HEAD[self.step_id]
        self.note=HINT[self.step_id]
        if self.released:self.note="闸门已锁定，Go2 走向绿色圆环。"
        if self.mode in ("sync","source") and self.synchronized and self.latch is None:self.note="接力通过，通道占用信号保持闸门开启。"
        if self.rejected and self.latch is None:self.note="过门信号已过期，Go2 继续等待按键。"
        if self.mode=="rush" and self.ever_open and not self.latch:self.note="已看到升门，两台都尝试直接通过。"
        if (self.synchronized or self.mode=="rush") and self.ever_open and not self.passed:self.headline="两台通过闸门"
        if self.mode=="manual":self.note="正在控制 "+self.pilot.upper()+"，另一台继续按传感器状态执行。"
        self.tip=d.qpos[:3].copy()
        self.progress=self.step_id/6
        self.risk=float(self.hits>0 or self.ever_open and not self.clearance and self.passed is None)
        if self.fallen:self.end(False,self.fallen+" 失去平衡","可回到干预前重试")
        elif self.hits>0:self.end(False,"碰到闸门","需要有一台先留在踏板上，等 G1 按下开关再通过")
        elif self.settle>=6 and self.latch is not None and self.ever:
            self.end(True,"双机均已通过",f"按钮 {self.button_max*1000:.1f} mm · 踏板复位 {self.restored} 次 · 无碰撞")
        elif self.frame>=(1990 if self.mode=="manual" else 900):
            self.end(False,"未在时限内会合","检查踏板和面板，或试试自动协作")

    def state(self):
        d=self.d
        x,y=self.robot_xy
        a,b=self.dog_xy
        h=float(self.walker.heading)
        return dict(press=self.latch is not None,gate=self.clearance,arrived=bool(self.passed),
            canBlock=False,canScan=False,route=[],yaw=h,ray=None,
            metrics=[metric("踏板受力",f"{self.pressure:.0f}","N"),
                     metric("门底净高",f"{self.lift:.2f}","m"),metric("按键行程",f"{self.button_max*1000:.1f}","mm"),
                     metric("Go2 距终点",f"{np.linalg.norm(self.dog_xy-self.dog_goal):.2f}","m")],
            relay=dict(pilot=self.pilot,go2=point([a,b,d.qpos[DOGQ+2]]),g1=point(d.qpos[:3]),
                       heading=round(self.puppy.heading(d),4),pad=self.on_pad,opening=self.opening,
                       high=self.clearance,latched=self.latch is not None,pressing=self.hand_at is not None,
                       clear=self.passed,beam=self.beam,sync=self.synchronized,attempts=self.attempts,lost=self.loss,
                       returned=self.restored,travel=round(self.plate_drop,5),dogGoal=point(self.dog_goal),
                       g1Goal=point(self.goal),treadle=point(self.plate_goal),gate=DOOR,latchedAt=self.latch,
                       sent=self.detected,age=self.message_age,rejected=self.rejected,
                       waiting=max(0,self.back_until-self.frame)))
