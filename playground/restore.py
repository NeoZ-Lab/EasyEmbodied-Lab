"""Physical loss of a previously completed subgoal, after G1 shuts the cabinet.

No state write after reset. Reobserve the cup from above, while the normal
fixture sensor reads the door. The controller never consumes the trial label,
true cup pose, contact history, kick magnitude, object orientation or reward.
"""
from __future__ import annotations
import numpy as np
import mujoco as mj
from .common import metric,vec,point
from .kitchen import Kitchen,CLOSED,LIMIT,door_sequence,NAMES
from .kitchen_rig import PLACEMENT,STATION,KNOB,SIDE

TASK="kitchen-restore"
CASES={"slide":"杯底被推离杯垫","door":"滑门回弹","both":"杯移和门弹同时发生",
       "graze":"杯子略有偏移","quiet":"无外力","tip":"杯身受撞，可能倾倒"}
MODES=("coach","flash","door","once","always","aim")
NOMINAL=PLACEMENT.copy()
ORIGIN=NOMINAL+vec(0.,-.034,.440)
GRID=np.stack(np.meshgrid(np.linspace(-.132,.132,89),np.linspace(-.165,.169,113)),axis=2).reshape(-1,2)
RAYS=np.c_[GRID,np.full(len(GRID),-.388)]
RAYS/=np.linalg.norm(RAYS,axis=1)[:,None]
GROUP=np.array([0,0,0,0,1,0],np.uint8)
OFFSET=vec(-.027,0.,0.)
RAISE=vec(0.,0.,.024)
SAFE=vec(-.108,0.,.025)
MARKS=[(332,"开门"),(532,"夹杯"),(689,"放杯"),(932,"关好门"),(949,"做判断"),(1069,"再夹"),(1200,"放回"),(1690,"结局")]


def overhead(m,d):
    """Masked 89 by 113 depth image. Calibrated box with a 52 mm top offset."""
    n=len(RAYS)
    ids=np.empty(n,np.int32)
    ranges=np.empty(n)
    mj.mj_multiRay(m,d,ORIGIN,RAYS.ravel(),GROUP,1,-1,ids,ranges,n,.68)
    hits=ids==m.geom("drink").id
    count=int(np.count_nonzero(hits))
    if count<65:return dict(valid=False,count=count)
    points=ORIGIN+RAYS[hits]*ranges[hits,None]
    high=np.quantile(points[:,2],.85)
    face=points[points[:,2]>=high-.003]
    if len(face)<30:return dict(valid=False,count=count)
    low=np.min(face[:,:2],axis=0)
    top=np.max(face[:,:2],axis=0)
    p=np.r_[(low+top)*.5,np.median(face[:,2])-.052]
    return dict(valid=True,count=count,point=point(p,6),xy=point(p[:2]-NOMINAL[:2],6),
                error=round(float(np.linalg.norm(p[:2]-NOMINAL[:2])),6),
                width=point(top-low,6),lift=round(float(p[2]-SIDE-.058),6))


def reachable(view):
    if not view["valid"]:return False
    dx,dy=view["xy"]
    span=view["width"]
    return (abs(dx)<.039 and -.077<=dy<=.025 and abs(view["lift"])<.009
            and .049<min(span) and max(span)<.084)


def select(strategy,view,door,recups,reslides):
    """Choose one remaining skill at a time. No rollout, contact or action labels."""
    if strategy=="once":return "leave"
    if strategy=="always":
        if not recups and reachable(view):return "replace"
        return "door" if not reslides else "leave"
    if strategy!="door" and not recups and reachable(view) and view["error"]>=LIMIT:
        return "replace"
    if not reslides and door is not None and door<CLOSED:return "door"
    return "leave"


def reposition(observed):
    source=observed+OFFSET
    dest=NOMINAL+OFFSET
    return [
        ("under",32,vec(STATION+.153,-.349,.934),.018,0.),
        ("line",41,source+SAFE,.114,0.),
        ("reach",32,source.copy(),.114,0.),
        ("grip",16,source.copy(),.044,0.),
        ("raise",16,source+RAISE,.044,0.),
        ("over",30,dest+RAISE,.044,0.),
        ("cross",18,dest+RAISE,.044,0.),
        ("lower",20,dest+[0,0,.004],.044,0.),
        ("release",16,dest+[0,0,.004],.111,0.),
        ("clear",31,dest+SAFE,.111,0.)]


class Restore(Kitchen):
    """One uninterrupted kitchen task, followed by at most one repair per subgoal."""
    def __init__(self,seed=0,strategy="flash",case=None):
        if strategy not in MODES:raise ValueError("unsupported restore strategy")
        super().__init__(seed,"auto","kitchen-closed")
        self.challenge=TASK
        self.policy=strategy
        self.title="G1 离场复查"
        self.steps=[*self.steps[:-1],"复查","离场"]
        self.objective="取杯关柜，复查桌面与门把手。只重做不合格的部分。"
        self.setup_fault(case or tuple(CASES)[seed%len(CASES)])
        self.recups=0
        self.repicking=False
        self.offset=None
        self.waiting=False
        self.answer=None
        self.inspections=[]
        self.decisions=[]
        self.cam=None
        self.contacts_after=0
        self.peak_after=0.
        self.first_drop=None
        self.first_close=None
        self.after_distance=None
        self.safety_stop=False

    def setup_fault(self,case):
        if case not in CASES:raise ValueError("bad kitchen test")
        self.incident=case
        self.happened=False
        self.force_slide=5.4 if not self.seed else float(np.random.default_rng(112801+self.seed).uniform(5.12,5.88))
        self.shove=-100
        self.magnitude=0.
        self.height=0.

    def kick(self,kind="slide"):
        self.magnitude={"tip":5.3,"graze":3.97}.get(kind,self.force_slide)
        self.shove=self.frame
        self.height=-.010 if kind=="tip" else -.045
        self.intervene("碰到杯子","杯子受到 40 ms 的横向外力，等待静止后再检查","alert",16)

    def control(self,action,value=None):
        if action in ("nudge","press"):
            if self.placed_once and self.frame-self.shove>16 and self.stage not in ("fold","away","leave"):
                self.kick()
            return
        super().control(action,value)

    def check(self):
        self.robot.advance()
        self.age+=1
        if self.age<17:return
        mj.mj_fwdPosition(self.m,self.d)
        handle=self.scan(True)
        self.latest_check=None if handle is None else round(float(KNOB[1]-handle[1]),5)
        self.cam=overhead(self.m,self.d)
        self.inspections.append(dict(frame=self.frame+1,door=self.latest_check,cup=self.cam))
        self.repicking=False
        self.waiting=True
        self.log("同时检查杯子和柜门",self.message())

    def message(self):
        v=self.cam
        desc=f'杯心偏差 {v["error"]*1000:.1f} mm' if v["valid"] else "没有看清杯子"
        if not reachable(v):desc+="，当前姿态或位置不适合重夹"
        gap="门把手不可见" if self.latest_check is None else f'滑门行程 {self.latest_check*1000:.0f} mm'
        return desc+"。"+gap+"。杯心需在 41 mm 内，柜门至少 260 mm。"

    def ask(self):
        if not self.waiting or self.answer is not None or self.decisions:return
        choices={"leave":"直接退回过道","door":"先补关柜门"}
        if reachable(self.cam):choices["replace"]="重新夹杯放到垫上"
        return dict(id="exit",frame=self.frame,title="还有哪一步值得重做？",info=self.message(),
                    choices=choices,reading=self.cam,door=self.latest_check)

    def choose(self,action):
        self.answer=action

    def resolve(self):
        self.waiting=False
        v=self.cam
        action=self.answer or select(self.policy,v,self.latest_check,self.recups,self.retries)
        self.answer=None
        self.decisions.append(action)
        if action=="replace" and not self.recups and reachable(v):
            self.recups+=1
            self.repicking=True
            self.proposal=np.array(v["point"])
            self.proposal[2]=NOMINAL[2]
            self.log("重新打开放杯目标",f'实测杯心偏差 {v["error"]*1000:.1f} mm，保留已完成的开柜和取杯')
            self.begin_sequence(reposition(self.proposal))
        elif action=="door" and not self.retries:
            self.retries+=1
            self.log("只重新关门","沿用之前的放杯结果，再检查两项")
            self.begin_sequence(door_sequence())
        else:
            if not reachable(v) and (not v["valid"] or v["error"]>=LIMIT or abs(v["lift"])>.009):
                self.safety_stop=True
                self.log("不盲抓","杯子倾斜或超出当前双指夹具的可达范围，记录本次未完成","alert")
            self.log("结束复查","按当前状态回到过道")
            self.begin_sequence([("away",36,vec(STATION+.196,-.218,.936),.022,0.)])

    def change(self,stage):
        super().change(stage)
        if stage=="cross" and self.repicking and self.policy!="aim":
            # Correct tool deflection only from a fresh top view after the transfer.
            mj.mj_fwdPosition(self.m,self.d)
            v=overhead(self.m,self.d)
            if v["valid"]:
                adjust=np.clip(-np.array(v["xy"]),-.033,.033)
                self.offset=point(adjust,6)
                for part in self.parts[:3]:part[2][:2]+=adjust
                self.log("放下前再测一次",f"两轴修正 {adjust[0]*1000:.1f} 和 {adjust[1]*1000:.1f} mm")

    def update(self):
        if self.waiting:self.resolve()
        if self.stage=="check" and not self.happened:
            self.happened=True
            if self.incident in ("door","both"):self.open_door()
            if self.incident in ("slide","both","graze","tip"):self.kick(self.incident)
        d=self.d
        if self.shove==self.frame:
            # Side load applied above the bottom of the cup, about its COM.
            d.xfrc_applied[self.cup_id]=[0,-self.magnitude,0,self.height*self.magnitude,0,0]
        else:d.xfrc_applied[self.cup_id]=0.
        before=self.stage
        super().update()
        if self.placed_once and self.first_drop is None:self.first_drop=self.frame+1
        if self.closed_once and self.first_close is None:self.first_close=self.frame+1
        if self.repicking:
            self.contacts_after+=int(self.held)
            self.peak_after=max(self.peak_after,float(self.cup[2]-NOMINAL[2]))
            if not self.terminal and self.mode!="manual":
                self.note="重新夹稳杯身，放回圆垫。门合上后不再开柜。"
                self.headline={"under":"从把手撤到桌边","line":"重新定位杯身","reach":"靠近偏移的杯子",
                    "raise":"把杯子抬离桌面","over":"回到圆垫上方","cross":"对准垫心",
                    "clear":"撤手，再检查杯子和门"}.get(before,NAMES[before])
        if self.waiting and not self.terminal:
            if self.after_distance is None:self.after_distance=self.miss
            self.headline="能离开了吗？"
            self.note=self.message()
        if self.happened and before=="check":self.step_id=6
        elif self.repicking:self.step_id=4
        elif self.stage in ("fold","away","leave"):self.step_id=7
        self.progress=1. if self.terminal=="success" else self.step_id/len(self.steps)

    def state(self):
        out=super().state()
        out["metrics"][3]=metric("放回 / 补关",f"{self.recups} / {self.retries}","次")
        out["restore"]=dict(checked=len(self.inspections),repick=self.recups,door=self.retries,settled=self.placed_once,
              once=self.closed_once,tilt=self.safety_stop,first=self.first_drop,protect=self.first_close,
              active=self.repicking,offset=self.offset,can_nudge=(self.placed_once and self.frame-self.shove>16 and self.stage not in ("fold","away","leave")),case=CASES[self.incident] if self.terminal else None)
        return out
