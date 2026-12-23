"""One continuous G1 episode from approach, through pick/slide, to departure.

Measurements use object-tagged depth rays and known fixture dimensions. The
standing controller acts only through joint torques. No equality attachment or
repositioning of the body, object or cabinet occurs after the first step.
"""
import math
import numpy as np
import mujoco as mj

from .common import World,vec,point,metric,clamp,blend
from .kitchen_rig import (Walker,Reach,STATION,STOCK,PLACEMENT,SIDE,WORK,
                          KNOB,LENGTH,WALK_READY,counter,step_in)

ENTRY=("kitchen-closed","kitchen-full")
TASKS=("kitchen","kitchen-shift","kitchen-return","kitchen-slip",*ENTRY)
OPENING=("tuck","knob","engage","slide","retreat","lowered")
MODES=("direct","auto","manual","once")
LIMIT=.041
CLOSED=.26
SENSOR=np.array([0,0,0,0,1,1],np.uint8)
COOK="端杯到圆垫、关好柜门、站稳后离开"
NAMES={"tuck":"收拢夹具准备开门","knob":"定位门把手","engage":"绕到把手外侧","slide":"拨开柜门",
       "retreat":"撤出手指","lowered":"检查开口并找杯","retry":"保持张开，再对准杯身","walk":"走到料理台","stand":"从踏步切换到站立","line":"把夹具对准杯子","reach":"伸进柜子",
       "grip":"夹住杯身","raise":"抬离层板","pull":"从柜内取出","cross":"向旁边移杯",
       "over":"移到杯垫上方","lower":"平稳放杯","release":"打开夹具","withdraw":"向后撤手",
       "under":"收拢夹具","up":"抬到把手高度","side":"对准把手外侧","in":"准备推门",
       "shut":"推合滑门","clear":"离开把手","check":"确认杯子和柜门","away":"避开杯子",
       "fold":"收手准备后退","leave":"退回过道"}
# Stationary segmented pinhole views, one facing the shelf and one facing the door handle.
def probe(m,d,door=False):
    n=127 if door else 91
    p=vec(STATION-.108,-.233 if door else -.167,KNOB[2] if door else STOCK[2])
    ys=np.linspace(-.52 if door else -.36,.52 if door else .36,n)
    zs=np.linspace(-.05,.05,5)
    ray=np.stack(np.meshgrid(ys,zs),axis=2).reshape(-1,2)
    rays=np.hstack((np.ones((len(ray),1)),ray))
    rays/=np.linalg.norm(rays,axis=1)[:,None]
    count=len(rays)
    ids=np.empty(count,np.int32)
    ds=np.empty(count)
    mj.mj_multiRay(m,d,p,rays.ravel(),SENSOR,1,-1,ids,ds,count,.69)
    hits=ids==m.geom("handle" if door else "drink").id
    xyz=p+rays[hits]*ds[hits,None]
    if not hits.any():return None
    front=xyz[xyz[:,0]<=np.min(xyz[:,0])+.0008]
    middle=(np.max(front[:,1])+np.min(front[:,1]))*.5
    solution=vec(float(np.median(front[:,0]))+(.0115 if door else .0315),middle,p[2])
    return solution,p,int(len(front))


def entry_sequence(handle):
    # Reach around the handle and push its opposite face. Stop short of
    # the hard limit to avoid sending the reaction impulse into the torso.
    A=STATION
    return [
        ("tuck",38,vec(A+.206,-.268,.940),.021,0.),
        ("knob",42,vec(A+.16,handle[1]-.063,1.075),.015,0.),
        ("engage",25,vec(handle[0],handle[1]-.060,1.075),.015,0.),
        ("slide",67,vec(A+.237,-.150,1.075),.015,0.),
        ("retreat",24,vec(A+.149,-.150,1.075),.015,0.),
        ("lowered",32,vec(A+.204,-.163,.94),.114,0.)]


def door_sequence():
    A=STATION
    return [
        ("under",50,vec(A+.205,-.163,.94),.02,0.),
        ("up",26,vec(A+.154,-.133,1.07),.015,0.),
        ("side",27,vec(A+.154,-.04,1.075),.015,.63),
        ("in",20,vec(A+.238,-.041,1.075),.015,.63),
        ("shut",66,vec(A+.239,-.346,1.075),.015,0.),
        ("clear",26,vec(A+.148,-.348,1.075),.015,0.)]


def carry_sequence(p):
    return [
        ("line",45,vec(STATION+.253,p[1],p[2]),.114,0.),
        ("reach",32,p.copy(),.114,0.),
        ("grip",14,p.copy(),.044,0.),
        ("raise",17,p+[0,0,.056],.044,0.),
        ("pull",30,vec(STATION+.242,p[1],p[2]+.056),.044,0.),
        ("cross",45,vec(STATION+.242,PLACEMENT[1],p[2]+.056),.044,0.),
        ("over",16,PLACEMENT+[0,0,.058],.044,0.),
        ("lower",24,PLACEMENT+[0,0,.004],.044,0.),
        ("release",15,PLACEMENT+[0,0,.004],.111,0.),
        ("withdraw",24,PLACEMENT+[-.121,0,.028],.111,0.)]


class Kitchen(World):
    title="G1 端杯关柜"
    human=True
    agents="G1 LSTM · 腕部逆运动学 · 双指夹具"
    steps=["到站","找杯","夹取","放杯","关门","离场"]
    camera=dict(eye=[-.74,-2.91,1.97],look=[1.18,-.15,.79],radius=6.,near=.012,scale=1.42,
                follow=[-.98,-1.37,.95],close=[-.67,-.58,.19],ground=-.07)
    dist="放杯后让门回弹，或在站立时接管右手。"

    def __init__(self,seed=0,mode="auto",challenge="kitchen"):
        if mode not in MODES or type(seed) is not int or not 0<=seed<=9999 or challenge not in TASKS:
            raise ValueError("bad kitchen request")
        super().__init__(counter(),"g1",seed,"auto" if mode=="manual" else mode)
        self.challenge=challenge
        self.initial_mode=self.mode
        self.wait_hand=mode=="manual"
        self.walker=Walker("g1",self.m,self.d)
        self.robot=Reach(self.m,self.d)
        self.cup_id=self.m.body("tumbler").id
        self.slide=self.m.joint("slide_shut").qposadr[0]
        self.rail=self.m.joint("slide_shut").dofadr[0]
        self.mug=self.m.joint("mug").qposadr[0]
        self.mugv=self.m.joint("mug").dofadr[0]
        self.jaws=tuple(self.m.body("jaw"+str(i)).id for i in range(2))
        self.door_id=self.m.body("kitchen_door").id
        self.tip=self.d.qpos[:3].copy()
        self.d.qpos[32:34]=.055
        self.d.qvel[31:33]=0.
        variation=vec(self.rng.uniform(-.012,.014),self.rng.uniform(-.008,.008),0.) if seed else vec(0.,0.,0.)
        if challenge not in ("kitchen","kitchen-closed"):variation[1]-=.044
        self.entry=challenge in ENTRY
        self.entered=False
        self.opening_contacts=0
        self.access=None
        self.objective=COOK
        if self.entry:
            self.d.qpos[self.slide]=LENGTH
            self.title="G1 从开柜到离场"
            self.steps=["到站","开柜","找杯","夹取","放杯","关门","离场"]
            self.objective="打开滑门，"+COOK
        self.d.qpos[self.mug:self.mug+3]+=variation
        self.initial=STOCK+variation
        mj.mj_forward(self.m,self.d)
        self.current_cmd=vec(0.,0.,0.)
        self.parts=[]
        self.age=0
        self.stage="walk"
        self.step_id=0
        self.retries=0
        self.closed_once=False
        self.placed_once=False
        self.regrips=0
        self.stuck=False
        self.grip_until=-1
        self.settled=0
        self.door_losses=0
        self.last_shut=False
        self.grasp_frames=0
        self.at_handle=0
        self.lift=0.
        self.max_tilt=0.
        self.angle=0.
        self.failed=False
        self.moved=0.
        self.changed=0
        self.force=0.
        self.pulse=-100
        self.knock=-100
        self.sensor=None
        self.proposal=None
        self.start_hand=None
        self.rebounded=False
        self.latest_check=None
        self.pick_frame=None
        self.open_now=True
        self.fallen=False
        self.violations=0
        self.ray=None
        self.prev_placement=False
        self.note=self.objective
        self.headline=NAMES["walk"]
        self.log("单次连续任务",self.objective,"system")

    def details(self):
        return super().details()|dict(geometry="kitchen",objective=self.objective,entry=self.entry)

    @property
    def cup(self):return self.d.qpos[self.mug:self.mug+3]

    @property
    def closure(self):return float(self.d.qpos[self.slide])

    @property
    def miss(self):return float(np.linalg.norm(self.cup[:2]-PLACEMENT[:2]))

    @property
    def standing(self):return self.walker.upright>.93 and self.d.qpos[2]>.68

    def placed(self):
        return bool(self.miss<LIMIT and abs(self.cup[2]-PLACEMENT[2])<.006 and
                    self.d.xmat[self.cup_id,8]>.968 and np.linalg.norm(self.d.qvel[self.mugv:self.mugv+3])<.025)

    def completed(self):
        return ((not self.entry or (self.entered and self.opening_contacts>1)) and self.placed() and self.lift>.03 and self.grasp_frames>5 and self.closure>=CLOSED and
                self.at_handle>1 and self.standing and self.d.qpos[0]<STATION-.435 and
                np.linalg.norm(self.d.qvel[:2])<.24)

    def control(self,action,value=None):
        if action=="keys":
            super().control(action,value)
            if self.keys.intersection("wasdqe") and self.mode!="manual":self.control("manual")
        elif action=="manual":
            if self.can_hand():
                self.mode="manual"
                self.manual_target=self.robot.position()
                self.manual_gap=2.*self.robot.target[-1]
                self.open_now=self.manual_gap>.073
                self.log("手动夹具","W S 前后 · A D 左右 · Q E 上下 · G 夹放","system")
        elif action=="auto":
            if self.mode=="manual":
                self.mode=self.initial_mode
                self.keys.clear()
                self.log("交还右手","从当前手部位置继续本段轨迹","system")
                self.resume=True
        elif action=="grip" and self.can_hand():
            if self.mode!="manual":self.control("manual")
            self.open_now=not self.open_now
        elif action=="disturb" and self.can_hand():
            self.jam()
        elif action=="bump" and self.frame-self.knock>12:
            self.knock=self.frame
            self.force=16. if self.num_interventions%2==0 else -16.
            self.intervene("侧推身体",f"横向 {self.force:.0f} N，持续 120 ms")
        elif action=="reopen" and self.closure>.07 and self.frame-self.pulse>15:
            self.open_door()

    def can_hand(self):
        return self.stage in {k[0] for k in self.parts} and self.stage not in ("fold","away","leave","check","walk","stand")

    def jam(self):
        self.stuck=True
        self.grip_until=self.frame+45
        self.intervene("夹具卡在张开位置","双指驱动器 1.8 秒后恢复响应","alert",45)

    def open_door(self):
        self.pulse=self.frame
        self.rebounded=True
        self.intervene("柜门回弹","沿滑轨施加 240 ms 的开门力","alert",42)

    def change(self,stage):
        self.stage=stage
        self.age=0
        self.resume=False
        self.strategy(NAMES[stage],"已完成的子任务保持原状" if self.retries else self.objective)

    def begin_sequence(self,parts):
        self.parts=parts
        self.change(self.parts[0][0])

    def scan(self,door=False):
        result=probe(self.m,self.d,door)
        if result is None:
            self.ray=None
            return None
        pt,origin,count=result
        self.ray=[point(origin),point(pt),False]
        self.sensor=dict(tick=self.frame,kind="door" if door else "cup",pixels=count,point=point(pt))
        return pt

    def ready(self):
        if self.entry:
            knob=self.scan(True)
            if knob is None:
                self.end(False,"未能定位把手","无法安全地开始开门")
                return
            self.log("先开门",f"把手在 {knob[1]*1000:.0f} mm，向内拨开后再找杯")
            self.begin_sequence(entry_sequence(knob))
        else:self.find_cup()

    def find_cup(self):
        seen=self.scan()
        if seen is None:
            self.end(False,"没有找到杯子","测距束未返回杯子表面")
            return
        self.proposal=seen if self.mode!="direct" else STOCK.copy()
        self.log("测量杯位" if self.mode!="direct" else "使用原杯位",
                 f"测到横向位置 {seen[1]*1000:.1f} mm · 目标 {self.proposal[1]*1000:.1f} mm")
        self.begin_sequence(carry_sequence(self.proposal))

    def arm(self):
        r=self.robot
        if self.mode=="manual":
            k=self.keys
            delta=vec(("w" in k)-("s" in k),("a" in k)-("d" in k),("q" in k)-("e" in k))
            self.manual_target=np.clip(self.manual_target+.004*delta,
                    [STATION+.125,-.463,.852],[STATION+.424,.043,1.129])
            self.manual_gap+=clamp((.115 if self.open_now else .04)-self.manual_gap,-.009,.009)
            r.move(self.manual_target,self.manual_gap,self.angle)
            self.headline="右手接管"
            self.note="手动控制夹具。点击交还后继续本段，接触结果会保留。"
            return
        current=self.parts[0]
        _,duration,dest,width,yaw=current
        if self.age==0 or self.resume:
            self.start_hand=r.position()
            self.start_width=2.*r.target[-1]
            self.start_angle=self.angle
            self.begin=self.age
            self.resume=False
        a=blend((self.age-self.begin+1)/(duration-self.begin))
        xyz=self.start_hand+a*(dest-self.start_hand)
        self.angle=self.start_angle+a*(yaw-self.start_angle)
        r.move(xyz,self.start_width+a*(width-self.start_width),self.angle)
        self.age+=1
        if self.age<duration:return
        final=self.stage
        self.parts.pop(0)
        if final=="raise" and self.mode=="auto" and not self.held and self.regrips<1:
            seen=self.scan()
            if seen is not None and abs(seen[0]-STOCK[0])<.045 and abs(seen[1]-STOCK[1])<.084:
                self.regrips+=1
                self.proposal=seen.copy()
                self.log("抬手后没有双指接触","重新测杯位，只补一次抓取","alert")
                self.begin_sequence([("retry",25,seen+[0,0,.056],.114,0.),
                                     ("reach",21,seen,.114,0.),*carry_sequence(seen)[2:]])
                return
        if self.parts:self.change(self.parts[0][0])
        elif final=="lowered":
            knob=self.scan(True)
            self.access=None if knob is None else round(float(KNOB[1]-knob[1]),5)
            if self.access is None or self.access>.028 or self.opening_contacts<2:
                self.end(False,"柜门还未打开","需要实际接触把手并将剩余行程降到 28 mm 内")
                return
            self.entered=True
            self.log("开口已足够",f"门剩余 {self.access*1000:.1f} mm · 现在找杯")
            self.find_cup()
        elif final=="withdraw":
            self.log("杯子已放稳" if self.placed() else "尚未满足放杯条件",f"离圆垫中心 {self.miss*1000:.1f} mm")
            self.begin_sequence(door_sequence())
        elif final=="clear":self.change("check")
        elif final=="away":
            self.rest=r.target.copy()
            self.change("fold")
        if final=="line":
            self.pick_frame=self.frame+1
            if self.wait_hand:
                self.control("manual")
                self.wait_hand=False

    def check(self):
        if self.challenge in ("kitchen-return","kitchen-full") and not self.rebounded and not self.age and self.closure>CLOSED:
            self.open_door()
        self.robot.advance()
        self.age+=1
        if self.age<17:return
        seen=self.scan(True)
        distance=KNOB[1]-seen[1] if seen is not None else 0.
        self.latest_check=round(float(distance),5)
        if self.mode=="auto" and distance<CLOSED and self.placed() and self.retries<2:
            self.retries+=1
            self.log("只重新关门",f"实测滑门行程 {distance*1000:.0f} mm，保留台面杯子","alert")
            self.begin_sequence(door_sequence())
        else:
            self.log("结束复查",f"滑门 {distance*1000:.0f} mm · 准备退回过道")
            self.begin_sequence([("away",36,vec(STATION+.196,-.218,.936),.022,0.)])

    def update(self):
        d,w=self.d,self.walker
        s=self.stage
        if s=="grip" and not self.stuck and self.challenge in ("kitchen-slip","kitchen-full"):self.jam()
        self.robot.blocked=self.frame<self.grip_until
        r=self.robot
        self.headline=NAMES[s]
        self.d.xfrc_applied[1,1]=self.force if self.frame-self.knock<3 else 0.
        self.d.qfrc_applied[self.rail]=-5.6 if self.frame-self.pulse<6 else 0.
        self.current_cmd=vec(0.,0.,0.)
        self.note=self.objective
        if self.sensor and self.frame-self.sensor["tick"]>34:self.ray=None
        if s=="walk":
            self.current_cmd=step_in(w,r,self.age)
            self.age+=1
            if self.age==180:
                self.start_leg=d.qpos[7:19].copy()
                self.change("stand")
        elif s=="stand":
            r.target[13]=.4+blend(self.age/32)*.25
            r.target[14]=.12+blend(self.age/32)*.19
            r.stand(self.start_leg,self.age)
            self.age+=1
            if self.age>=47:self.ready()
        elif s=="check":
            self.note="等待柜门停稳，读取把手位置。"
            self.check()
        elif s=="fold":
            r.target[:]=self.rest+(WALK_READY-self.rest)*blend((self.age+1)/44)
            r.target[25:]=.025
            r.advance()
            self.age+=1
            if self.age==50:self.change("leave")
        elif s=="leave":
            self.current_cmd=vec(-.245 if 10<self.age<77 else 0.,0.,0.)
            w.advance(self.current_cmd)
            self.age+=1
            self.note="离开时再次核对杯子、柜门和身体状态。"
        else:
            self.note="按 G 夹放，键盘或方向键盘可随时接管。" if self.can_hand() else "双脚保持站立。"
            self.arm()
        self.readback()
        if s=="leave" and self.age>=105:
            ok=self.completed()
            reason=("杯子离开圆垫" if not self.placed() else "柜门仍没合上" if self.closure<CLOSED else
                    "已回到过道" if ok else "未满足接触或离场条件")
            self.end(ok,"端杯关柜完成" if ok else reason,
                     f"杯位偏差 {self.miss*1000:.1f} mm · 门 {self.closure*1000:.0f} mm · 再关 {self.retries} 次")
        if self.frame>=2200:self.end(False,"超过操作时间","回到最近的正确姿态再试一次")

    def readback(self):
        d=self.d
        self.tip=d.qpos[:3].copy()
        touching=set()
        pushing=False
        for a,b in d.contact.geom:
            bodies=set(self.m.geom_bodyid[[a,b]])
            if self.cup_id in bodies:touching.update(bodies.intersection(self.jaws))
            if self.door_id in bodies and bodies.intersection(self.jaws):pushing=True
        self.grasp_frames+=int(len(touching)==2)
        if self.entry and not self.entered:self.opening_contacts+=int(pushing)
        else:self.at_handle+=int(pushing)
        self.held=len(touching)==2
        self.lift=max(self.lift,float(self.cup[2]-STOCK[2]))
        self.max_tilt=max(self.max_tilt,math.degrees(math.acos(clamp(self.walker.upright,-1.,1.))))
        done=self.placed()
        if self.prev_placement and not done and self.placed_once:self.violations+=1
        self.prev_placement=done
        self.settled=self.settled+1 if done and not touching else 0
        if self.settled>=8:self.placed_once=True
        if self.closure>=CLOSED and (not self.entry or self.entered):
            self.closed_once=True
            self.last_shut=True
        elif self.last_shut:
            self.door_losses+=1
            self.last_shut=False
        if self.mode!="manual":self.open_now=bool(self.robot.target[-1]>.0365)
        self.step_id=(0 if self.stage=="walk" else 1 if self.stage in ("stand","line") else
                      2 if self.stage in ("reach","grip","raise","pull","retry") else
                      3 if self.stage in ("cross","over","lower","release","withdraw") else
                      5 if self.stage in ("away","fold","leave") else 4)
        if self.entry:
            if self.stage in OPENING or self.stage=="stand":self.step_id=1
            elif self.step_id:self.step_id+=1
        self.progress=self.step_id/len(self.steps)
        self.risk=clamp(max(float(self.placed_once and not done),float(self.closed_once and self.closure<CLOSED),
                       1.-self.walker.upright),0.,1.)
        if self.walker.upright<.56 or d.qpos[2]<.45:
            self.fallen=True
            self.end(False,"失去平衡","改变干扰时刻或力度，再试一次")

    def state(self):
        hand=self.robot.position()
        plan=None if self.proposal is None else point(self.proposal)
        metrics=[metric("双指间距",f"{self.d.qpos[32:34].sum()*1000:.1f}","mm"),
                 metric("杯子偏差",f"{self.miss*1000:.1f}","mm"),
                 metric("滑门行程",f"{self.closure*1000:.0f}","mm"),
                 metric("重新关门",self.retries,"次")]
        return dict(metrics=metrics,ray=self.ray,yaw=round(self.walker.heading,4),standing=bool(self.standing),
                    arrived=self.stage!="walk",press=False,gate=False,canBlock=False,canScan=False,route=[],
                    kitchen=dict(entry=self.entry,entered=self.entered,opening=self.opening_contacts,access=self.access,stage=self.stage,can=self.can_hand(),hand=point(hand),cup=point(self.cup),
                    target=point(PLACEMENT),fingers=bool(self.held),closed=self.closure>=CLOSED,
                    placed=self.placed(),plan=plan,sensor=self.sensor,gripClosed=not self.open_now,
                    door=point(self.d.body("kitchen_door").xpos),fraction=round(self.closure/LENGTH,4),
                    tilt=round(self.max_tilt,2),retried=self.retries,repick=self.regrips,stuck=self.robot.blocked,once=self.placed_once,
                    walked=float(self.d.qpos[0]),reported=self.latest_check))
