"""Right a fallen cup by temporarily giving back a completed door goal.

The wrist uses the original 8-DOF Jacobian and torque controller. No constraint
is added between the gripper, the cup and the cabinet. A masked view of the
visible rim and side permits only a narrow class of sideways poses.
"""
from __future__ import annotations
import numpy as np
import mujoco as mj
from .common import vec,point,metric,blend
from .kitchen import entry_sequence,door_sequence
from .kitchen_rig import SIDE,KNOB
from .restore import Restore,ORIGIN,RAYS

TASK="kitchen-right"
MODES=("coach","direct","clearance","blind","leave")
MASK=np.array([1,0,0,0,1,0],np.uint8)
MARKS=[(689,"放杯"),(932,"碰倒前"),(949,"做判断"),(1156,"让开把手"),
       (1336,"夹杯"),(1396,"转腕"),(1472,"放正"),(1800,"补关"),(2150,"结局")]


def estimate(m,d):
    ids=np.empty(len(RAYS),np.int32)
    ds=np.empty(len(RAYS))
    mj.mj_multiRay(m,d,ORIGIN,RAYS.ravel(),MASK,1,-1,ids,ds,len(RAYS),.68)
    a,b=(ids==m.geom(name).id for name in ("drink","rim"))
    record={"cup_pixels":int(a.sum()),"rim_pixels":int(b.sum()),"can":False}
    if a.sum()<130 or b.sum()<12:return record
    body=ORIGIN+RAYS[a]*ds[a,None]
    lip=ORIGIN+RAYS[b]*ds[b,None]
    middle=np.mean(body,axis=0)
    top=np.mean(lip,axis=0)
    delta=top-middle
    height=middle[2]-SIDE
    # Require a low long side, the rim at the outer end, and both faces in view.
    pose=(.056<height<.083 and delta[1]<-.030 and abs(delta[0])<.018 and
          1.831<middle[0]<1.867 and -.534<middle[1]<-.473)
    return record|dict(center=point(middle),rim=point(top),height=round(float(height),5),can=bool(pose))


def orientation(yaw,pitch):
    y,t=np.deg2rad([yaw,pitch])
    u,v=np.cos(y),np.sin(y)
    c,s=np.cos(t),np.sin(t)
    return np.array([[u*c,-v,u*s],[v*c,u,v*s],[-s,0,c]])


def rotate_plan(observation,blind):
    x,aim=(1.842,-.485) if blind else (float(observation["center"][0])-.009,float(observation["center"][1])+.021)
    theta,final,az=47.,-22.,-54.
    out=vec(1.847,-.391,.914)
    return [
        ("手腕退到桌边",24,vec(1.73,-.34,.956),.024,0.,0.),
        ("掌心朝向杯底",28,vec(1.79,-.402,.966),.036,-89.,28.),
        ("双指跨到两侧",34,vec(x,aim+.042,.975),.114,-90.,theta*.84),
        ("靠近横放的杯身",28,vec(x,aim,.905),.112,-90.,theta),
        ("夹住杯身侧面",18,vec(x,aim,.905),.034,-90.,theta),
        ("抬离台面",25,vec(x-.014,aim+.021,.962),.034,-90.,theta),
        ("向上转腕",32,vec(1.824,-.433,.993),.034,-90.,17.),
        ("杯口朝上",28,vec(1.827,-.421,.989),.034,az,final),
        ("移回垫心",34,out,.034,az,final),
        ("松开杯子",16,out,.114,az,final),
        ("撤出夹具",26,out+[-.007,.004,.122],.114,az,final+4),
        ("避开柜角",33,vec(1.715,-.379,1.021),.114,-32.,0.),
        ("转回正面",36,vec(1.71,-.272,.963),.048,-5.,7.),
        ("回到关门准备位",18,vec(1.74,-.286,.943),.022,0.,0.)]


class Righting(Restore):
    """One decision, optional clearance, side grasp, turn, release and close."""
    def __init__(self,seed=0,strategy="clearance",load=None):
        if strategy not in MODES:raise ValueError("unknown upright strategy")
        super().__init__(seed,"once",case="tip")
        self.challenge=TASK
        self.turn_policy=strategy
        self.shock=float(load if load is not None else 5.3 if seed in (0,5) else
                         np.random.default_rng(2871591+seed).uniform(5.0,5.6))
        self.turning=None
        self.phase=None
        self.roll=[]
        self.body_view=None
        self.struck=False
        self.n_turn=0
        self.righted=False
        self.up_mm=0.
        self.access_again=None
        self.restart=None
        self.open_again=0
        self.closed_after=0
        self.palm=self.m.body("tongs").id
        self.title="G1 扶起倒杯"
        self.objective="杯子倾倒后，给转腕留出空间，扶正杯子再把门合好。"
        self.steps=["到站","开柜","取杯","放杯","关门","扶杯","补关","离场"]

    def kick(self,kind="tip"):
        super().kick(kind)
        if kind=="tip":self.magnitude=self.shock

    def check(self):
        super().check()
        if self.waiting:
            self.body_view=estimate(self.m,self.d)
            if not self.decisions:
                self.log("看杯口和侧面",self.interpret())

    def interpret(self):
        v=self.body_view
        if not v or not v["can"]:return "杯口朝向不清或杯子离手太远。当前不适合侧夹。"
        return (f'测到杯身侧面高出桌面 {v["height"]*1000:.0f} mm，杯口朝外。'
                '夹爪要转到杯子两侧。观察把手和手腕之间的空隙。')

    def ask(self):
        if not self.waiting or self.answer is not None or self.decisions:return
        choices={"leave":"保持柜门关闭，结束本局"}
        if self.body_view["can"]:
            choices.update(direct="原地转腕去侧夹",clearance="先让开把手，扶正后再关门")
        return dict(id="upright",frame=self.frame,title="这次要重新开门吗？",info=self.interpret(),
                    choices=choices,rim=self.body_view)

    def resolve(self):
        if self.decisions:
            return super().resolve()
        method=self.answer or self.turn_policy
        if method=="coach":method="clearance"
        if not self.body_view["can"] or method=="leave":
            self.answer="leave"
            return super().resolve()
        self.answer=None
        self.waiting=False
        self.decisions.append(method)
        self.turning=method
        self.restart=self.frame
        self.stage="retry"
        self.parts=[]
        self.resume=False
        self.age=0
        self.yaw=self.pitch=0.
        self.last_target=None
        if method=="direct":
            self.log("保持柜门关闭","尝试直接转腕，若掌根碰到门则停止","system")
            self.start_rolling()
        else:
            handle=self.scan(True)
            if handle is None:
                self.end(False,"把手不可见","未继续尝试侧夹")
                return
            self.phase="space"
            self.log("暂时撤销关门目标","沿滑轨推开把手，给腕部留出旋转空间","alert")
            steps=[("向下收腕",28,vec(1.71,-.347,.948),.018,0.),*entry_sequence(handle)]
            names=["向下收腕","收拢夹具","对准把手","绕到把手外侧","让开把手","后退","复测空隙"]
            self.roll=[(label,n,dst,gap,np.rad2deg(yaw),0.) for label,(_,n,dst,gap,yaw) in zip(names,steps)]

    def start_rolling(self):
        self.body_view=estimate(self.m,self.d)
        if not self.body_view["can"]:
            self.end(False,"杯口超出投影视野","无法确认侧夹位置")
            return
        self.phase="turn"
        self.last_target=None
        self.roll=rotate_plan(self.body_view,self.turning=="blind")

    def arm(self):
        if not self.phase:
            return super().arm()
        label,duration,point_end,width,yaw,pitch=self.roll[0]
        r=self.robot
        if not self.age:
            self.start_hand=r.position() if self.phase=="space" or self.last_target is None else self.last_target
            self.start_width=2*r.target[-1]
            self.y0=self.yaw
            self.p0=self.pitch
            if label in ("让开把手","夹住杯身侧面","向上转腕","松开杯子"):
                self.log(label,"保持足底站立，由腕部和手臂协同完成姿态变化")
        a=blend((self.age+1)/duration)
        position=self.start_hand+a*(point_end-self.start_hand)
        self.yaw=self.y0+a*(yaw-self.y0)
        self.pitch=self.p0+a*(pitch-self.p0)
        r.solve(position,orientation(self.yaw,self.pitch))
        r.target[-2:]=(self.start_width+a*(width-self.start_width))*.5
        r.advance()
        mj.mj_fwdPosition(self.m,self.d)
        self.headline=label
        self.note=("先给手腕让路。扶正后会再次检查门。" if self.phase=="space" else
                   "按杯口朝向从侧面夹住，抬起转腕，让杯底重新朝向桌面。")
        if self.phase=="turn":
            for a,b in self.d.contact.geom:
                if {self.m.geom_bodyid[a],self.m.geom_bodyid[b]}=={self.palm,self.door_id}:
                    self.struck=True
                    self.end(False,"掌根撞到柜门","转腕时把手占据了手腕需要经过的位置，接触后停止。")
                    return
        self.age+=1
        if self.age<duration:return
        self.roll.pop(0)
        self.age=0
        self.last_target=point_end.copy()
        if self.roll:return
        if self.phase=="space":
            handle=self.scan(True)
            self.access_again=None if handle is None else float(KNOB[1]-handle[1])
            if self.access_again is None or self.access_again>.05:
                self.end(False,"让出的空间不足","把手仍在转腕路径内")
                return
            self.start_rolling()
        else:
            self.angle=0.
            self.phase=None
            if self.turning=="direct":
                self.change("check")
            else:
                self.retries=1
                self.log("恢复柜门目标","完成转腕和撤手后再补关一次")
                self.begin_sequence(door_sequence())

    def update(self):
        super().update()
        if self.turning and self.frame>=self.restart:
            if self.phase=="space" and self.door_contact():self.open_again+=1
            if self.phase=="turn":
                self.n_turn+=int(self.held)
                if self.held:self.up_mm=max(self.up_mm,float(1000*(self.cup[2]-SIDE)))
            if self.phase is None and self.door_contact():self.closed_after+=1
            if self.placed():self.righted=True
        if self.phase:self.step_id=5
        elif self.happened and self.stage not in ("fold","away","leave"):
            self.step_id=6 if self.decisions else 5
        elif self.step_id>2 and not self.happened:self.step_id-=1
        self.progress=1. if self.terminal=="success" else self.step_id/len(self.steps)
        if self.terminal=="success":
            self.headline="杯子已扶正，门已关好"
        if self.waiting and not self.decisions:
            self.headline="怎么扶起倒杯？"
            self.note=self.interpret()

    def door_contact(self):
        for a,b in self.d.contact.geom:
            i,j=self.m.geom_bodyid[[a,b]]
            if (i==self.door_id and j in self.jaws) or (j==self.door_id and i in self.jaws):return True
        return False

    def completed(self):
        return bool(super().completed() and self.n_turn>=6 and self.up_mm>88 and
                    (self.turning=="direct" or self.open_again>1 and self.closed_after>1))

    def state(self):
        out=super().state()
        out["metrics"][3]=metric("侧夹接触",self.n_turn,"帧")
        out["restore"]["case"]="杯子倾倒" if self.terminal else None
        out["righting"]=dict(stage=self.phase,contacts=self.n_turn,blocked=self.struck,
             height=round(self.up_mm,1),righted=self.righted,release=self.open_again,close=self.closed_after)
        return out
