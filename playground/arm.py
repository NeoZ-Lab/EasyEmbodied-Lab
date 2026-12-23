"""Closed-loop skills on a single Panda: mechanism contact and a continuous household task."""
from __future__ import annotations

from collections import deque
import math

import numpy as np
import mujoco as mj

from .common import World, vec, point, metric, blend, clamp, DT
from .optic import observe, displacement
from .cup_policy import lookup
from .workbench import (workcell, Panda, REST, DRAW, SWITCH, COASTER, MUG,
                       OPEN_DIST, CLOSE_DIST, PRESS_DIST, slider, MUG_H, SHELF)

LABELS={"open":"开柜门","drawer":"开抽屉","door":"关柜门","switch":"按按钮","find":"找杯子",
        "grasp":"夹起","place":"放上杯垫","verify":"撤手复查"}
TARGETS={"drawer":OPEN_DIST-.012,"door":CLOSE_DIST-.012,"switch":PRESS_DIST}
SAMPLE_GROUPS=np.array([1,0,0,0,1,0],np.uint8)
ZERO=vec(0,0,0)
UP=vec(0,0,1)


class Manipulate(World):
    learn_name="hand"
    def __init__(self,scene="arm",seed=0,mode="auto",challenge="normal",**kwargs):
        self.house=scene=="home"
        super().__init__(workcell(self.house),scene,seed,mode)
        self.title="取杯、放好、关门" if self.house else "抽屉、滑门和按钮"
        self.agents="Panda · 腕部测距 · 阻抗控制" if self.house else "Panda · 接触反馈 · 关节控制"
        self.dist="移动杯子或弹开柜门，观察任务是否回退。" if self.house else "给滑轨施力或增加按键阻力，观察是否会重试。"
        self.challenge=challenge
        self.camera=dict(eye=[1.375,-1.314,1.195],look=[.296,0,.19],radius=2.33,near=.009,
                         scale=.395,close=[.758,-.664,.564],follow=[.22,-.57,.28],ground=-.742)
        self.robot=Panda(self.m,self.d)
        self.optic=None
        self.first_view=None
        self.advice=None
        self.cup_selector="default"
        self.visual={}
        self.stroke_samples=[]
        self.observed_press=0.
        self.rescans=0
        self.fine_checks=0
        self.skipped_checks=0
        self.button_origin=SWITCH.copy()
        self.layout={}
        if not self.house and challenge=="layout":
            sign=1 if seed%2==0 else -1
            self.layout=dict(cabinet_base=[self.rng.uniform(-.053,.045),0.,0.],
                             drawer_base=[0.,self.rng.uniform(-.055,.051),0.],
                             button_base=[-self.rng.uniform(.047,.072),sign*self.rng.uniform(.014,.044),0.])
            for n,xyz in self.layout.items():
                self.d.mocap_pos[self.m.body(n).mocapid[0]]=xyz
            self.log("设备重新布置","拉手、滑门、按钮的位置已变化","system")
            mj.mj_forward(self.m,self.d)
        self.cup_id=self.m.body('cup').id if self.house else -1
        self.controlled=["door"] if self.house else ["drawer","door","switch"]
        self.goal=([challenge] if challenge in self.controlled and not self.house else
                   ["find","grasp","place","door"] if self.house else list(self.controlled))
        self.initially_closed=self.house and challenge in ("closed","routine")
        self.opened=False
        self.working_area="cabinet"
        self.check_again=False
        if self.initially_closed:self.goal.insert(0,"open")
        self.steps=[LABELS[k] for k in self.goal]+["复查"]
        self.attempts={k:0 for k in LABELS}
        self.touched=set()
        self.contacts=set()
        self.maxpress=0.
        self.est=None
        self.beam=None
        self.grasped=False
        self.seen=False
        self.lifted=False
        self.placed=False
        self.slipped=False
        self.last_hold=False
        self.cup_shifted=False
        self.current=""
        self.pending=deque()
        self.remaining=deque()
        self.validated=set()
        self.violations=0
        self.secured=False
        self.max_lift=0.
        self.fault_kind=""
        self.fault_time=0
        self.imposed=False
        self.shock=0.
        self.tray_frames=0
        self.tray_sign=1.
        self.manual=REST.copy()
        self.manual_gap=1.
        self.script_label=""
        self.resume_mode=mode if mode!="manual" else "auto"
        self.side_effects=set()
        self.blocked=set()
        self.block_ticks=0
        self.obstacle_contact=0
        self.drawer_id=self.m.body("drawer_block").id if not self.house else -1
        self.base_id=self.m.body("button_base").id if not self.house else -1
        self.pre_values={k:self.q(k) for k in self.controlled}
        if self.house:
            if self.initially_closed:
                self.d.joint("door").qpos[0]=CLOSE_DIST
                self.log("柜门关闭","从关门状态开始，取杯前需要先打开滑门","system")
            if seed:
                xy=self.rng.uniform([-.013,-.022],[.02,.025])
                self.d.joint("cup_free").qpos[:2]+=xy
            mj.mj_forward(self.m,self.d)
        else:
            if seed:
                for k in ("drawer","door"):
                    self.d.joint(k).qpos[0]=self.rng.uniform(0.,.037)
                self.pre_values={k:self.q(k) for k in self.controlled}
                mj.mj_forward(self.m,self.d)
        self.tip=self.robot.tip.copy()
        self.pending.extend(self.goal+["verify"])
        self.headline=("准备开柜门" if self.initially_closed else "准备搜索杯子") if self.house else "准备接触机构"
        self.note="自动执行时可以随时施加干扰或手动接管"
        self.path_fraction=0.
        self.total_span=0
        self.rolling=0
        self.phase_age=0
        self.finished_phases=0
        self.stable=0
        self.drive=None
        self.last_metrics={}
        self.prev_q=None
        self.floor_offset=0.
        self.initial=self.cup.copy() if self.house else DRAW.copy()
        if mode=="manual":self.strategy("手动控制","WASD 移动，Q / E 升降，G 切换夹爪")
        else:self.strategy("准备任务", " → ".join(self.steps))

    def q(self,key):
        return float(self.d.joint(key).qpos[0])

    @property
    def cup(self):
        return self.d.xpos[self.cup_id]

    def upright(self):
        return float(self.d.xmat[self.cup_id,8])

    def gap(self):
        return float(np.linalg.norm(self.cup[:2]-COASTER[:2]))

    def on_mat(self):
        return bool(self.gap()<.049 and self.upright()>.971 and
                    abs(self.cup[2]-(MUG_H/2+COASTER[2]))<.011 and
                    (self.robot.width>.069 or np.linalg.norm(self.robot.tip-self.cup)>.097) and
                    self.cup_id not in self.contacts and
                    np.linalg.norm(self.d.joint("cup_free").qvel[:3])<.068)

    def passed(self,k):
        if k=="drawer" or k=="door":return self.q(k)>=TARGETS[k] and k in self.touched
        if k=="switch":return self.maxpress>=PRESS_DIST and k in self.touched
        if k=="open":return self.opened
        if k=="find":return self.seen
        if k=="grasp":return self.grasped and self.lifted
        if k=="place":return self.on_mat() and self.grasped and self.lifted
        return False

    def measure_part(self,k,show=True):
        p=observe(self,k,show=show)
        if p is not None:
            self.visual[k]=displacement(k,p,self.house)
            if k=="switch":
                if "switch" in self.touched:
                    self.observed_press=max(self.observed_press,self.visual[k])
            return p
        return None

    def visual_success(self,k):
        if k=="switch":return self.observed_press>=PRESS_DIST and k in self.touched
        if k in self.controlled:
            return self.visual.get(k,0.)>=TARGETS[k] and k in self.touched
        return self.passed(k)

    def move(self,pos,frames,gap,text,settle=4):
        self.remaining.append([np.asarray(pos,dtype=float),frames,gap,text,settle,None,0])
        self.total_span+=frames+settle

    def safe_lift(self):
        p=self.robot.tip.copy()
        if p[2]<.273:
            p[2]=.321
            self.move(p,21,self.robot.open,"竖直撤离",5)

    def next_phase(self):
        if not self.pending:self.pending.append("verify")
        k=self.current=self.pending.popleft()
        self.step_id=self.goal.index(k) if k in self.goal else len(self.goal)
        self.phase_age=0
        self.attempts[k]+=1
        self.total_span=0
        self.remaining.clear()
        self.pre_values={key:self.q(key) for key in self.controlled}
        self.beam=None
        self.headline=LABELS[k]
        self.stable=0
        self.script_label=LABELS[k]+(" · 重试" if self.attempts[k]>1 else "")
        if k=="drawer":
            self.strategy(self.script_label,"闭合手指越过凸缘，向外拉动至少 126 mm")
            p=self.measure_part(k)
            base=DRAW.copy()
            if p is not None:base[0]=p[0]
            if p is not None and self.mode=="auto":base[:2]=p[:2]
            end=DRAW.copy()
            end[1]=base[1]
            self.safe_lift()
            self.move(base+[.036,0,.14],21,0.,"绕到拉手后方")
            self.move(base+[.036,0,.017],16,0.,"下探到拉手背面")
            self.move(end+[-.118,0,.017],22,0.,"沿滑轨向外拉",7)
            self.move(end+[-.118,0,.138],17,0.,"抬手后复查行程",8)
        elif k=="open":
            self.strategy(self.script_label,"从把手外侧推向开门端，撤手确认")
            tab=slider(True)
            p=self.measure_part("door")
            loc=tab+vec(0,CLOSE_DIST,0)
            if p is not None:loc[:2]=p[:2]
            self.safe_lift()
            self.move(loc+[0,.059,.151],29,0.,"移到把手外侧")
            self.move(loc+[0,.059,.016],17,0.,"下探至手柄右侧")
            self.move(tab+[0,.025,.016],28,0.,"反向推开滑门",6)
            self.move(tab+[0,.025,.146],17,0.,"撤手确认开门",9)
        elif k=="door":
            self.strategy(self.script_label,"推到轨道末端，撤手后检查有无回弹")
            tab=slider(self.house)
            p=self.measure_part(k)
            loc=tab.copy()
            if p is not None:loc[1]=p[1]
            if p is not None and self.mode=="auto":
                loc[:2]=p[:2]
                tab[0]=p[0]
            self.safe_lift()
            self.move(loc+[0,-.066,.151],26 if self.house else 37,0.,"接近橙色把手")
            self.move(loc+[0,-.066,.016],17,0.,"贴近把手侧面")
            self.move(tab+[0,.16,.016],28,0.,"侧推柜门",6)
            self.move(tab+[0,.16,.146],17,0.,"撤手，检查回弹",9)
        elif k=="switch":
            self.strategy(self.script_label,"压入 13 mm 后释放，记录手指接触时的峰值")
            self.safe_lift()
            p=self.measure_part(k)
            if p is not None and self.mode=="auto":self.button_origin[:2]=p[:2]
            self.move(self.button_origin+[0,0,.184],22,0.,"定位圆形开关")
            self.move(self.button_origin+[0,0,-.013],20,0.,"向下按压",8)
            self.move(self.button_origin+[0,0,.193],19,0.,"松开按钮")
        elif k=="find":
            self.strategy(self.script_label,"通过腕部合成分割与深度估计杯心")
            self.safe_lift()
            self.est=None
            self.first_view=None
            if self.working_area=="table":
                self.strategy("重新定位桌面","从杯垫上方扫描移位的杯子")
                self.move(vec(.39,-.195,.358),25,1.,"保持柜门关闭，观察杯垫")
                self.move(vec(.39,-.198,.322),20,1.,"复查杯垫周围",5)
            else:
                self.move(vec(.55,.145,.358),22,1.,"打开夹爪，观察柜内")
                self.move(vec(.582,.241,.322),20,1.,"扫描当前货架",5)
        elif k=="grasp":
            if self.est is None:
                self.end(False,"没有检测到杯子","射线未命中货架上的杯体")
                return
            self.strategy(self.script_label,"两指接触、抬高杯底后才算抓取成功")
            c=self.est.copy()
            self.move(vec(c[0],c[1],.314),15,1.,"对准杯口",7)
            self.move(c+[0,0,.027],26,1.,"保持夹爪打开并下降",7)
            self.move(c+[0,0,.027],12,0.,"闭合夹爪确认双侧接触",6)
            self.move(vec(c[0],c[1],.322),28,0.,"竖直提起，检查有无滑落",6)
        elif k=="place":
            self.strategy(self.script_label,"越过柜门，到杯垫上方后下降并释放")
            self.move(COASTER+[0,0,.315],42,0.,"将杯子移至杯垫上方")
            self.move(COASTER+[0,0,.075],29,0.,"轻放在杯垫上",5)
            self.move(COASTER+[0,0,.075],11,1.,"松爪等待杯子静止",7)
            self.move(COASTER+[0,0,.303],23,1.,"检查杯子是否竖直",6)
        else:
            self.strategy("撤手复查","所有子目标必须在同一个回合成立")
            self.safe_lift()
            self.move(REST,24,1.,"回到安全高度，检查最终状态",16)

    def scan(self):
        start=self.robot.tip.copy()
        if start[2]<.27:return
        estimate=observe(self,"cup",show=self.est is None or self.phase_age%5==0)
        if estimate is not None:
            self.beam=[point(start),point(estimate+[0,0,MUG_H/2]),False]
            if self.est is None:
                self.first_view=self.optic
                self.log("发现杯子","根据腕部深度和杯口分割估计中心","ok")
            self.est=estimate
            self.seen=True
        else:self.beam=[point(start),point(start+vec(0,0,-.24)),True]

    def check_center(self):
        policy=self.cup_selector if self.attempts["grasp"]==1 else "default"
        if policy=="rua":
            self.advice=lookup(self)
            policy=self.advice["tool"]
            if policy=="fallback":
                msg="正反序选择不同" if self.advice["matched"] else "当前观测与离线库不匹配"
                self.log("回退到本地预测门控",msg,"system")
            else:
                self.log("Fast-RUA · 缓存命中","复测杯位" if policy=="inspect" else "沿用第一次测量","agent")
        if policy=="reuse":
            self.skipped_checks+=1
            return
        if (policy!="inspect" and self.use_prediction and self.monitor
            and len(self.monitor.recent)>=16 and self.working_area=="cabinet"):
            if max(list(self.monitor.recent)[-19:])<=1.:
                self.skipped_checks+=1
                self.log("省去一次复查","预测范围内，沿用首次测距结果","agent")
                return
            self.log("再次观察","近期预测偏差超限，复测杯口","agent")
        self.fine_checks+=1
        measured=observe(self,"cup",show=True)
        if measured is None or self.est is None:return
        diff=float(np.linalg.norm(measured[:2]-self.est[:2]))
        if diff<.0045:return
        self.est=measured
        self.rescans+=1
        for seg in list(self.remaining)[1:]:
            seg[0][:2]=measured[:2]
        self.log("重新瞄准",f"腕部测到杯口移动 {diff*1000:.1f} mm，修正下降点","agent")

    def finish_phase(self):
        k=self.current
        self.finished_phases+=1
        if k=="verify":
            issues=[j for j in self.goal if not self.passed(j)]
            if self.house and self.stable<8 and "place" not in issues:issues.append("place")
            if self.blocked.intersection(issues):
                self.end(False,"抽屉被固定底座挡住","已撤力并完成其他可执行目标。抽屉未到 126 mm，需重新布置设备。")
            elif not issues:
                self.end(True,"全部完成","杯子直立在杯垫上，柜门已关，手臂已撤离" if self.house else
                         "、".join(LABELS[j] for j in self.goal)+"均已通过接触和行程检查")
            elif (self.house and self.mode=="auto" and self.attempts["verify"]<3
                  and "place" in issues and self.placed and self.upright()>.96):
                self.working_area="table"
                self.check_again=True
                self.lifted=self.grasped=False
                self.log("杯子移出杯垫","从桌面重新定位并取放，保留已完成的关门目标","alert")
                self.pending=deque(["find","grasp","place"]+(["door"] if "door" in issues else [])+["verify"])
            elif self.mode=="auto" and self.attempts["verify"]<3 and all(x in self.controlled and self.attempts[x]<3 for x in issues):
                self.log("检测到回退","补做"+"、".join(LABELS[j] for j in issues),"alert")
                self.pending=deque(issues+["verify"])
            else:self.end(False,"最终状态未通过","未完成"+"、".join(LABELS[j] for j in issues))
            return
        if k=="open":
            p=self.measure_part("door")
            self.opened=bool(p is not None and self.visual["door"]<.018 and "door" in self.touched and self.q("door")<.018)
            ok=self.opened
        elif k in self.controlled:
            if k!="switch":self.measure_part(k)
            ok=self.visual_success(k)
            self.stroke_samples.append(dict(item=k,visual=round(self.observed_press if k=="switch" else self.visual.get(k,0.),5),
                                       travel=round(self.maxpress if k=="switch" else self.q(k),5),
                                       seen=k in self.touched,passed=ok,physical=self.passed(k)))
        else:ok=self.passed(k)
        if k=="place" and ok:
            self.placed=True
            self.secured=True
        if ok:
            self.validated.add(k)
            self.log("通过 · "+LABELS[k],self.inspect(k),"ok")
        else:
            self.log("复查未通过",LABELS[k]+"，"+self.inspect(k),"alert")
            if k in self.blocked:
                self.log("保留未完成项","检测到与按键底座的持续碰撞，跳过重复拉动","alert")
            elif self.mode=="auto" and self.attempts[k]<3:
                if k=="grasp":
                    self.pending.appendleft("grasp")
                    self.pending.appendleft("find")
                elif k=="place":
                    if self.cup[2]<.135 and self.cup[1]>.095 and self.upright()>.94:
                        self.pending.extendleft(("place","grasp","find"))
                    else:self.end(False,"杯子偏离杯垫","保留当前状态，避免关门造成二次碰撞")
                else:self.pending.appendleft(k)
            elif k in ("grasp","place","find","open"):
                self.end(False,"取放未完成","保留当前物理状态，终止后续关门动作")
        self.current=""

    def inspect(self,k):
        if k=="open":return f"已打开 {1000*(CLOSE_DIST-self.q('door')):.1f} mm"
        if k in ("drawer","door"):return f"行程 {1000*self.q(k):.1f} mm"
        if k=="switch":return f"接触峰值 {1000*self.maxpress:.1f} mm"
        if k=="find":return "检测到杯体" if self.est is not None else "未命中杯体"
        if k=="grasp":return f"杯心高度 {self.cup[2]*1000:.1f} mm"
        if k=="place":return f"杯垫偏差 {self.gap()*1000:.1f} mm"
        return ""

    def force_fault(self,key,manual=False):
        if key not in self.controlled:return
        if key=="switch":
            self.fault_kind=key
            self.fault_time=14
            info="增加按键反力"
        else:
            self.fault_kind=key
            self.fault_time=9
            info="抽屉被推回" if key=="drawer" else "柜门受力回弹"
        if manual:self.intervene(info,"施加短暂的外力")
        else:self.log(info,"扰动试验","alert")

    def control(self,action,value=None):
        if action=="keys":
            super().control(action,value)
            if self.keys.intersection({"w","s","a","d","q","e"}) and self.mode!="manual":
                self.control("manual")
        elif action=="manual":
            self.mode="manual"
            self.manual=self.robot.tip.copy()
            self.manual_gap=self.robot.open
            self.strategy("手动接管","WASD 移动，Q / E 升降，G 切换夹爪")
        elif action=="grip":
            if self.mode!="manual":self.control("manual")
            self.manual_gap=1. if self.manual_gap<.5 else 0.
        elif action=="auto":
            self.mode=self.resume_mode
            self.keys.clear()
            if self.house:
                if self.on_mat() and self.lifted:redo=[] if self.passed("door") else ["door"]
                elif self.grasped and self.cup[2]>.15 and self.cup_id in self.contacts:redo=["place","door"]
                else:redo=(["open"] if self.initially_closed and not self.opened else [])+["find","grasp","place","door"]
            else:redo=[j for j in self.goal if not self.passed(j)]
            self.pending=deque(redo+["verify"])
            self.current=""
            self.remaining.clear()
            self.strategy("交还控制","按未完成的目标继续")
        elif action=="disturb":
            key=self.current if self.current in self.controlled else self.controlled[0]
            if (key=="switch" and self.phase_age<36) or (key!="switch" and self.q(key)<.037):
                self.imposed=True
                self.intervene("干扰已排队","在下一次机构动作时施力")
            else:self.force_fault(key,True)
        elif action=="reopen":
            self.force_fault("door",True)
        elif action=="tray" and self.house:
            self.tray_sign=-1. if self.q("tray_y")>.002 else 1.
            self.tray_frames=11
            self.intervene("托盘滑动","托盘受到侧向力，杯子会随托盘移动")
        elif action=="nudge" and self.house:
            self.shock=1. if self.cup[1]<.21 else -1.
            self.intervene("碰了一下杯子","杯身受到一次横向冲量")

    def forces(self):
        d=self.d
        if self.house:
            d.xfrc_applied[self.cup_id,1]=1.68*self.shock
            self.shock=0.
        k=self.current
        if k in self.controlled and (self.imposed or (self.challenge=="jam" and
                k==("door" if self.house else self.goal[0]) and self.attempts[k]==1 and k not in self.side_effects)):
            if (k=="switch" and self.phase_age>=39) or (k in ("door","drawer") and
                    len(self.remaining)==1 and self.remaining[0][6]>=10):
                self.imposed=False
                self.side_effects.add(k)
                self.force_fault(k)
        if self.house and self.challenge in ("regress","routine") and k=="verify" and self.phase_age==4 and "late_door" not in self.side_effects:
            self.side_effects.add("late_door")
            self.force_fault("door")
        if self.house and self.challenge in ("shift","routine") and k=="grasp" and self.phase_age==3 and not self.cup_shifted:
            self.cup_shifted=True
            self.tray_sign=-1. if self.cup[1]>.211 else 1.
            self.tray_frames=10
            self.log("托盘滑动","首次定位后，杯子随托盘移位","alert")
        if self.house:
            adr=self.m.joint("tray_y").dofadr[0]
            d.qfrc_applied[adr]=self.tray_sign*1.06 if self.tray_frames>0 else 0.
            if self.tray_frames>0:self.tray_frames-=1
        for j in self.controlled:
            adr=self.m.joint(j).dofadr[0]
            force=0.
            if self.fault_time and self.fault_kind==j:
                if j=="switch":force=-min(55.,max(0.,self.q(j)*5800.))
                else:force=-2.88 if j=="drawer" else -3.18
            d.qfrc_applied[adr]=force
        if self.fault_time:self.fault_time-=1

    def evidence(self):
        d=self.d
        self.contacts.clear()
        touched=set()
        pinch=set()
        pinned=False
        for a,b in d.contact.geom:
            i,j=self.m.geom_bodyid[a],self.m.geom_bodyid[b]
            if not self.house and ((i==self.drawer_id and j==self.base_id) or
                                   (j==self.drawer_id and i==self.base_id)):
                pinned=True
            if j in self.robot.fingers:i,j=j,i
            if i not in self.robot.fingers or j in self.robot.fingers:continue
            self.contacts.add(j)
            if j==self.cup_id:pinch.add(i)
            name=self.m.body(j).name
            if name=="drawer_block":touched.add("drawer")
            if name=="door_block":touched.add("door")
            if name=="button_body":touched.add("switch")
        self.touched.update(touched)
        if self.current=="drawer" and self.mode=="auto":
            self.block_ticks=self.block_ticks+1 if pinned else 0
            self.obstacle_contact+=int(pinned)
            if self.block_ticks>=4 and "drawer" not in self.blocked and self.q("drawer")<TARGETS["drawer"]:
                # A fixed housing is in the path. Unload before retreating vertically.
                self.blocked.add("drawer")
                self.strategy("固定障碍挡住滑轨","抽屉与按键底座持续接触，先卸力再撤手")
                p=self.robot.tip.copy()+[.022,0.,0.]
                self.remaining.clear()
                self.total_span=self.phase_age
                self.move(p,7,0.,"松开拉手",2)
                self.move(p+[0.,0.,.137],17,0.,"撤手并标记未完成",6)
        if not self.house and "switch" in touched:self.maxpress=max(self.maxpress,self.q("switch"))
        if not self.house and self.current=="switch" and "switch" in touched:
            if self.q("switch")>self.observed_press+.0001:self.measure_part("switch")
        if self.house:
            if len(pinch)==2 and self.robot.open<.5:
                if not self.grasped:self.log("夹爪接触","左右指垫同时接触杯体","ok")
                self.grasped=True
            if self.grasped and len(pinch)==2 and self.cup[2]>.212:self.lifted=True
            self.max_lift=max(self.max_lift,float(self.cup[2]))
            if self.current=="find" and self.phase_age>16 and (self.phase_age%3==0 or self.phase_age==self.total_span):self.scan()
            if self.current=="grasp" and self.phase_age==22 and self.mode=="auto":self.check_center()
            if self.on_mat():self.stable+=1
            else:
                if self.secured:
                    self.log("杯子移动","已经完成的放置目标失效","alert")
                    self.violations+=1
                    self.secured=False
                self.stable=0
        for j in self.controlled:
            if j not in self.validated or j=="switch" or self.current==j:continue
            if self.q(j)<TARGETS[j]:
                self.validated.remove(j)
                self.violations+=1
                self.log("已完成目标回退",LABELS[j]+"需要复查","alert")

    def update(self):
        manual=self.mode=="manual"
        if manual:
            self.headline="手动控制夹爪"
            self.note="W / S 前后，A / D 横移，Q / E 升降，G 开合"
            k=self.keys
            self.manual+=.0065*vec(("w" in k)-("s" in k),("a" in k)-("d" in k),("q" in k)-("e" in k))
            self.manual=np.clip(self.manual,[.238,-.416,.021],[.653,.391,.422])
            target=self.manual.copy()
            gap=self.manual_gap
        else:
            if not self.remaining:self.next_phase()
            if self.terminal:return
            seg=self.remaining[0]
            if seg[5] is None:seg[5]=self.robot.desired.copy()
            seg[6]+=1
            target=seg[5]+(seg[0]-seg[5])*blend(seg[6]/seg[1])
            gap=seg[2]
            self.note=seg[3]
            self.headline=self.script_label
            self.phase_age+=1
        self.forces()
        self.robot.advance(target,gap)
        self.tip=self.robot.tip.copy()
        self.evidence()
        if not manual and self.remaining and self.remaining[0] is seg:
            if seg[6]>=seg[1]+seg[4]:
                self.remaining.popleft()
                if not self.remaining:self.finish_phase()
            self.path_fraction=min(1.,self.phase_age/max(1,self.total_span))
            if not self.terminal:self.progress=(self.step_id+self.path_fraction)/len(self.steps)
        self.risk=clamp(float(np.linalg.norm(self.tip-target))/.11,0.,1.)
        if self.house and (self.cup[2]<-.04 or self.upright()<.49):
            self.end(False,"杯子倾倒或掉落","保留现场，复查最后一次接触")
        if self.frame>=(3000 if manual else 1650):self.end(False,"超过操作用时","尚未满足全部目标")

    def state(self):
        if self.house:
            metrics=[metric("夹爪开度",f"{self.robot.width*1000:.0f}","mm",self.robot.width/.08),
                     metric("距杯垫",f"{self.gap()*100:.1f}","cm"),
                     metric("柜门",f"{clamp(self.q('door')/CLOSE_DIST*100,0,100):.0f}","%",self.q('door')/CLOSE_DIST),
                     metric("状态回退",self.violations,"次")]
        else:
            metrics=[metric("抽屉",f"{1000*self.q('drawer'):.0f}","mm",self.q('drawer')/TARGETS["drawer"]),
                     metric("柜门",f"{1000*self.q('door'):.0f}","mm",self.q('door')/TARGETS["door"]),
                     metric("按压峰值",f"{1000*self.maxpress:.1f}","mm",self.maxpress/PRESS_DIST),
                     metric("重试",sum(max(0,x-1) for x in self.attempts.values()),"次")]
        return dict(metrics=metrics,checks=[self.passed(k) for k in self.goal]+[self.terminal=="success"],
                    advice=self.advice,checksExtra=self.fine_checks,skipped=self.skipped_checks,
                    optic=self.optic if self.optic and self.frame-self.optic["tick"]<45 else None,
                    ray=self.beam,contact=bool(self.contacts),goalPos=point(self.robot.desired),
                    gap=round(self.robot.width,5),skill=self.current,
                    phase=round(float(self.path_fraction),3),
                    retries=sum(max(0,x-1) for x in self.attempts.values()))
