"""Go2 and G1 share a navigation task, observation-limited branch selector and scoring."""
from __future__ import annotations

from functools import lru_cache
import math

import mujoco as mj
import numpy as np

from .common import (World, elem, shape, body, vec, point, box, cyl, clamp, blend, limit,
                     xml_model, metric, DT, INK, GREEN, CYAN, ORANGE, STEEL, BLUE,
                     CREAM, WOOD, WHITE, METAL, CERAMIC)
from .locomotion import Walker, locomotion_xml
from .quadruped import Quadruped, go2_xml
from .readiness import generate, should_probe, FIRST, EXTRA, MISSING

BARRIER=2.85
GAP=1.34
FINISH=5.58
PANEL_X=FINISH+.461
PANEL_Y=-.113
PANEL_Z=.952
BADGE='ee592c'
BEIGE='d8d4ca'
TAN='deb68c'
SENSOR=np.array([0,0,0,0,1,0],np.uint8)
FACE=np.array([0,0,0,0,0,1],np.uint8)


def barrier(node,name,x,y,width,height=.82):
    b=body(node,name,[x,y,.0],mocap=True)
    # Only the collider in group 4 is sampled by the short-range scanner.
    box(b,[0,0,height*.5],[.49,width,height],"f4a04f",solid=True,name=name+"_shell",group=4)
    for z in (.075,height-.08):
        box(b,[0,0,z],[.506,width+.012,.075],INK)
    for side in (-1,1):
        for off in np.arange(-width*.5+.15,width*.5-.035,.23):
            box(b,[.25*side,off,height*.5],[.012,.091,.34],WHITE,euler=[-.40,0,0])
        box(b,[0,side*(width/2+.002),height*.5],[.32,.013,.32],ORANGE)
        box(b,[0,side*(width/2+.013),height*.5],[.235,.013,.059],WHITE)
    for dx in (-.135,.135):
        box(b,[dx,0,height+.006],[.063,width-.12,.015],"f6bd75")
    return b


def plant(node,pos,scale=1):
    p=body(node,None,pos)
    f=scale
    cyl(p,[0,0,.18*f],.215*f,.36*f,WHITE)
    cyl(p,[0,0,.35*f],.19*f,.04*f,WOOD)
    cyl(p,[0,0,.07*f],.219*f,.034*f,"9bb5b1")
    for j,color in enumerate(["288a76","529783","33836a","56a78c","1a765d","7eb399","1d6c61"]):
        a=j*2.37
        h=(.48+.09*(j%3))*f
        shape(p,"ellipsoid",[.14*f*math.sin(a),.14*f*math.cos(a),.34*f+h*.45],[.065*f,.117*f,h*.53],color,
              euler=[-.54*math.cos(a),.54*math.sin(a),a])


def panel(node):
    p=body(node,"station",[PANEL_X,PANEL_Y,0],mocap=True)
    box(p,[.151,0,.56],[.185,.69,1.12],METAL,name="console",solid=True)
    box(p,[.144,0,.052],[.23,.77,.104],INK)
    box(p,[.054,0,.631],[.018,.574,.914],INK)
    box(p,[.039,0,.602],[.022,.49,.262],"2f4659")
    for i in range(3):
        box(p,[.026,0,.565+.044*i],[.01,.28 if i==0 else .32,.018],CYAN if i==2 else STEEL)
    box(p,[.142,0,1.14],[.25,.72,.044],CERAMIC)
    b=body(p,"plunger",[0,0,PANEL_Z])
    elem(b,"joint",name="panel_press",type="slide",axis=[1,0,0],range=[0,.037],
         limited=True,damping=2.,stiffness=110.,frictionloss=.1,solreflimit=[.01,1])
    cyl(b,[.021,0,0],.122,.042,ORANGE,name="panel_switch",euler=[0,math.pi*.5,0],
        mass=.067,solid=True,group=5,friction=[.32,.003,.0001])
    cyl(b,[-.002,0,0],.086,.004,"ffc275",euler=[0,math.pi*.5,0])
    box(b,[-.005,0,0],[.003,.08,.021],WHITE)
    box(b,[-.005,0,0],[.003,.021,.08],WHITE)


@lru_cache(maxsize=2)
def track(robot):
    root=go2_xml() if robot=="go2" else locomotion_xml(robot)
    node=root.find("worldbody")
    # Paint is non-colliding. Ground is the original, flat MuJoCo plane.
    box(node,[2.8,0,-.085],[8.8,5.3,.166],"dae2df")
    box(node,[2.8,0,-.022],[8.78,4.3,.042],"e3e6e0")
    for side in (-1,1):
        y=side*2.245
        box(node,[2.8,y,.081],[8.58,.12,.162],STEEL,name="rail"+str(side),solid=True,group=4)
        box(node,[2.8,y,.167],[8.6,.128,.022],CERAMIC)
        box(node,[2.8,y-side*.145,.001],[8.6,.048,.002],WHITE)
        for i in range(8):
            x=-.9+i*1.042
            box(node,[x,y,.174],[.57,.128,.008],GREEN if i%2 else INK)
        for i in range(5):
            x=-.7+i*1.735
            box(node,[x,y-side*.25,.001],[.028,.13,.002],STEEL)
        for x in (1.76,3.96):
            box(node,[x,y,.37],[.108,.123,.39],INK)
            box(node,[x,y,.564],[.114,.127,.082],CYAN)
    for x in (-1.49,7.07):
        box(node,[x,0,.08],[.12,4.57,.16],STEEL,solid=True,group=4,name="end"+str(x))
    # Low wall, storage cubbies and a small bank of trial beacons.
    box(node,[2.8,2.602,.38],[8.66,.18,.76],"95a9b4")
    box(node,[2.8,2.6,.77],[8.72,.21,.037],CERAMIC)
    for i in range(7):
        box(node,[i*1.12-.54,2.504,.38],[1.033,.034,.65],"b9c7c8" if i!=3 else GREEN)
    for i in range(3):
        h=.48+i*.17
        box(node,[4+i*.63,2.57,h/2+.79],[.61,.46,h],TAN if i%2 else WOOD)
        for j in range(2):
            box(node,[4+i*.63,2.33,.79+h*(.25+.5*j)],[.56,.026,h*.46],BEIGE)
            box(node,[4+i*.63,2.309,.8+h*(.25+.5*j)],[.178,.021,.044],STEEL)
    for x,y,f in [(-1.09,2.53,1.18),(.76,2.57,.92),(6.6,2.54,1.35),(6.74,-2.5,.87)]:
        plant(node,[x,y,.8 if y>0 else 0],f)
    box(node,[.09,0,.002],[.985,1.05,.004],"b5cbd2")
    for z in [-.41,.41]:
        box(node,[.09,z,.005],[.77,.03,.004],WHITE)
    cyl(node,[FINISH,0,.002],.467,.004,"8dcdc0")
    cyl(node,[FINISH,0,.005],.396,.003,"b0dfd2")
    for i in range(2):
        box(node,[FINISH,0,.008],[.21 if i else .036,.036 if i else .21,.003],WHITE)
    for branch in (-1,1):
        for u in range(7):
            box(node,[1.85+u*.31,branch*GAP,.002],[.163,.035,.004],WHITE)
    barrier(node,"middle",BARRIER,0,1.46)
    barrier(node,"side",BARRIER,GAP,1.52)
    if robot=='g1':
        panel(node)
        eq=root.find("equality")
        if eq is None:eq=elem(root,"equality")
        elem(eq,"joint",name="panel_latch",joint1="panel_press",polycoef=[0,0,0,0,0],
             active=False,solref=[.004,1.],solimp=[.998,.999,.001])
    return xml_model(root)


def choose_lane(prior,view):
    """Pure and identical for both morphologies. No access to map or seed."""
    if view.get(prior)=="blocked":return -prior
    if view.get(-prior)=="clear":return -prior
    return prior


def side_name(direction):
    return '左' if direction>0 else '右'


def navpoints(side):
    return [vec(1.91,side*GAP),vec(3.83,side*GAP),vec(4.99,0.),vec(FINISH,0.)]


class Walk(World):
    agents="机载测距 · 共享选路 · 关节力矩控制"
    dist="落下挡板或施加一次横向力，观察机器人能否稳住并改道。"
    learn_name="stride"

    def __init__(self,scene="go2",seed=0,mode="auto",challenge="normal",**kwargs):
        super().__init__(track(scene),scene,seed,mode)
        self.human=scene=="g1"
        self.title="G1 走到面板按键" if self.human else "Go2 绕开临时路障"
        self.walker=(Walker if self.human else Quadruped)(scene,self.m,self.d)
        self.camera=dict(eye=[2.82,-6.7,4.6],look=[2.65,0,.24],radius=10,near=.03,scale=1.6,
                         follow=[-1.53,-2.73,1.39 if self.human else 1.11],
                         close=[1.4,-1.76,1.08],ground=-.1)
        self.steps=["起步","侦测","选择支路","到站"]+(["对齐","按键"] if self.human else [])
        self.challenge=challenge
        self.target=vec(FINISH,0.)
        self.d.qpos[1]=0. if seed==0 else self.rng.uniform(-.088,.088)
        self.default_lane=1
        self.closure=1 if seed%2==0 else -1
        self.course=generate(seed,challenge=="far") if challenge in ("late","far") else None
        self.gate_x=self.course.x if self.course else BARRIER
        self.gate_y=self.course.y if self.course else 0.
        self.trigger=self.course.trigger if self.course else .77
        if self.course:self.closure=self.course.initial
        self.last_sample=None
        self.probe_age=None
        self.resampled=False
        self.has_flipped=False
        self.dropout=False
        self.request_probe=False
        self.reference_start=None
        self.station=challenge in ("station","offset","resist")
        self.barrier_frame=None
        self.view={}
        self.decision=0
        self.route=[self.target]
        self.scan_start=None
        self.picked=None
        self.ray=None
        self.force=0.
        self.bump_at=-10
        self.hits=self.near=self.presses=self.peak=0
        self.is_touching=False
        self.max_pitch=0.
        self.travel=0.
        self.fallen=False
        self.station_start=None
        self.arm_start=None
        self.max_presses=3
        self.hold=0
        self.arrived=False
        self.reached=None
        self.pressed=None
        self.press_request=False
        self.adjust=0.
        self.last_press=0.
        self.aim_x=FINISH
        self.aim_y=0.
        self.pitch_offset=0.
        self.blocked_ticks=0
        self.last_hit=-100
        self.range_history=[]
        self.auto_mode=mode if mode!="manual" else "auto"
        self.follow_slow=0
        self.fence_ids={g for g in range(self.m.ngeom) if self.m.geom_group[g]==4}
        self.switch_id=self.m.geom("panel_switch").id if self.human else -1
        self.hand_id=self.m.body("right_wrist_roll_rubber_hand").id if self.human else -1
        self.panel_slot=self.m.body("station").mocapid[0] if self.human else -1
        self.latch=self.m.eq("panel_latch").id if self.human else -1
        self.lock_next=challenge=="resist"
        self.arm_touch=False
        self.attempt_peak=0.
        self.realigns=0
        self.hand_retries=0
        self.recheck=None
        self.panel_reading=None
        self.diagnosis=""
        if self.station:
            self.d.qpos[0]=FINISH-1.3
            self.d.qpos[1]+=.06
        if self.human and challenge=="offset":
            self.d.mocap_pos[self.panel_slot,:2]+=self.rng.uniform([.139,-.055],[.198,.055])
        self.place_gates()
        mj.mj_forward(self.m,self.d)
        self.tip=self.d.qpos[:3].copy()
        self.headline="靠近终点" if self.station else "准备出发"
        self.note="W / S 前后，A / D 转向，Q / E 横移。按键可随时接管。"
        if mode=="manual":self.strategy("手动驾驶","键盘或屏幕方向键控制速度")
        else:self.strategy("向目标前进","使用相同的路径跟踪器，速度指令交给步态策略")
        self.current_cmd=vec(0,0,0)
        self.press_touch=False

    @property
    def position(self):return self.d.qpos[:2]

    @property
    def heading(self):return self.walker.heading

    def place_gates(self):
        # Lower physical gates from below the deck. Racing the barrier is blocked upstream.
        height=-1.02 if self.barrier_frame is None else -1.02*(1.-blend((self.frame-self.barrier_frame)/8.))
        self.d.mocap_pos[0,:]=[self.gate_x,self.gate_y,height]
        outer=height
        if self.course and self.course.flip>0 and self.reference_start is not None:
            dt=self.frame-self.reference_start-self.course.flip
            if 0<=dt<=8:
                # Lower the moving barrier before it emerges on the other side.
                outer=-1.02*blend(min(dt,8-dt)/4.)
            if dt>=4 and not self.has_flipped:
                self.closure*=-1
                self.has_flipped=True
                self.log("路障换侧","通道发生变化，先前的读数可能失效","alert")
        self.d.mocap_pos[1,:]=[self.gate_x,self.gate_y+self.closure*GAP,outer]

    def barrier(self,side,manual=False):
        if self.position[0]>1.62:
            if manual:self.log("距离过近","挡板保持原位，避免与机器人重叠","system")
            return
        self.closure=side
        self.last_sample=None
        self.resampled=False
        self.probe_age=None
        if manual:self.has_flipped=True
        if self.barrier_frame is None:
            self.barrier_frame=self.frame
            self.reference_start=self.frame+8
        self.view.clear()
        self.scan_start=None
        self.picked=None
        self.route=[self.target]
        self.decision=0
        if manual:self.intervene("变更路况",side_name(side)+"侧和中路封闭")
        else:self.log("路况变化","临时隔离栏升起","alert")

    def measure(self,lane):
        """Directional range test in a narrow FOV, only when the policy is looking there."""
        x,y=self.position
        if self.course and self.reference_start is not None:
            elapsed=self.frame-self.reference_start
            lost=self.course.blank<=elapsed<self.course.back
            if lost and not self.dropout:self.log("测距缺帧","暂停更新，旧读数仍在缓存","alert")
            if not lost and self.dropout:self.log("测距恢复","可以重新观察通道","ok")
            self.dropout=lost
            if lost:return None
        delta=vec(self.gate_x-x,self.gate_y+GAP*lane-y)
        direction=math.atan2(delta[1],delta[0])
        if abs(limit(self.heading-direction))>.242:return None
        length=float(np.linalg.norm(delta))
        start=vec(x,y,.32)
        ray=vec(delta[0],delta[1],0.)/length
        index=np.array([-1],np.int32)
        distance=mj.mj_ray(self.m,self.d,start,ray,SENSOR,1,-1,index)
        visible=distance>0 and distance<length+.101
        self.ray=[point(start),point(start+ray*(distance if visible else length+.29)),bool(visible)]
        return "blocked" if visible else "clear"

    def control(self,action,value=None):
        if action=="keys":
            super().control(action,value)
            if self.keys.intersection({"w","s","a","d","q","e"}) and self.mode!="manual":
                self.control("manual")
        elif action=="manual":
            self.mode="manual"
            self.strategy("手动驾驶","W / S 前后，A / D 转向，Q / E 横移")
        elif action=="auto":
            self.keys.clear()
            self.mode=self.auto_mode
            self.station_start=None
            self.follow_slow=8
            x,y=self.position
            if self.barrier_frame is not None:
                if x<1.9:
                    self.route=[self.target];self.scan_start=None;self.picked=None;self.view.clear()
                elif x<3.62:
                    self.route=navpoints(1 if y>=0 else -1)[1:]
                else:self.route=navpoints(1)[2:] if x<4.72 else [self.target]
            else:self.route=[self.target]
            self.strategy("恢复自动导航","按当前位置重新生成航点")
        elif action in ("block_left","block_right"):
            self.barrier(1 if action=="block_left" else -1,True)
        elif action=="scan" and self.picked is None and self.mode not in ("manual","direct","fixed"):
            self.request_probe=True
            self.intervene("追加一次观察","转向后停留 0.84 s，读取最新测距")
        elif action=="bump" and self.frame-self.bump_at>=10:
            self.bump_at=self.frame
            self.force=(76. if self.human else 36.)*(1. if self.num_interventions%2==0 else -1.)
            self.intervene("横向冲击",f"{abs(self.force):.0f} N × 120 ms")
        elif action=="press" and self.human and self.arm_start is None:
            self.press_request=True
        elif action=="lock" and self.human and self.pressed is None:
            if self.arm_start is None:
                self.lock_next=True
                self.intervene("按钮卡滞","下一次伸手期间将锁住弹簧")
            else:
                self.d.eq_active[self.latch]=True
                self.intervene("按钮卡滞","手臂撤回后解锁")

    def nav(self):
        x,y=self.position
        yaw=self.heading
        prior=self.default_lane
        if self.frame<13:
            return vec(0,0,0)
        if self.barrier_frame is not None and self.picked is None and x<2.12:
            self.step_id=1
            hold=self.frame-self.barrier_frame
            if hold<8:
                self.headline="前方出现隔离栏"
                self.note="减速，等待挡板就位"
                return vec(.09,0,0)
            if self.scan_start is None:
                self.scan_start=self.frame
                self.strategy("中路关闭","先验选择"+side_name(prior)+"侧")
            if self.mode!="direct":
                elapsed=self.frame-self.scan_start
                bearing=math.atan2(self.gate_y+GAP*prior-y,self.gate_x-x)
                error=limit(bearing-yaw)
                self.headline="转向复查" if self.mode!="fixed" else "等时转向"
                self.note="共享决策器读取测距结果" if self.mode!="fixed" else "执行相同转向，保留预选路线"
                current=self.measure(prior)
                if current:
                    self.view[prior]=current
                    self.last_sample=self.frame
                if self.dropout:self.note="测距缺帧，暂时只有历史读数"
                if elapsed<FIRST:
                    return vec(.044,0.,clamp(2.94*error,-1.,1.))
                if self.probe_age is None:
                    self.probe_age=MISSING if self.last_sample is None else self.frame-self.last_sample
                    self.resampled=self.request_probe or should_probe(self.mode,self.probe_age)
                    if self.course or self.resampled:
                        age="暂无读数" if self.last_sample is None else f"最近读数距今 {self.probe_age*40} ms"
                        self.log("停稳后再看" if self.resampled else "使用已有读数",age,"agent")
                if self.resampled and elapsed<FIRST+EXTRA:
                    self.headline="停稳再测一次"
                    self.note="等待新的测距" if current is None else "已收到新测距，复核通道"
                    return vec(0.,0.,clamp(2.94*error,-1.,1.))
            obs=self.view if self.mode not in ("fixed","direct") else {}
            side=choose_lane(prior,obs)
            self.decision=side
            self.picked=self.frame
            self.route=navpoints(side)
            if self.course:
                for p in self.route[:2]:p+=vec(self.gate_x-BARRIER,self.gate_y)
            read="封闭" if self.view.get(prior)=="blocked" else "畅通" if prior in self.view else "未观测"
            self.strategy("改走"+side_name(side)+"侧" if side!=prior else "保持"+side_name(side)+"侧",
                          "左侧"+read+"，"+("采纳测距" if obs else "采用原计划"))
            self.range_history.append([self.frame,read,side])
        if self.picked is not None and x<3.76:
            self.step_id=2
            self.headline="穿过"+side_name(self.decision)+"侧通道"
            self.note="跟踪安全航点，监测姿态和碰撞"
        else:
            self.step_id=3 if x>3.76 else 0
            self.headline="接近终点" if self.step_id else "沿中线前进"
            self.note="准备调整站位" if self.human and self.step_id else "跟踪目的地，避开赛道边界"
        while len(self.route)>1:
            waypoint=self.route[0]
            if np.linalg.norm(waypoint-self.position)<.255 or x>waypoint[0]+.08:self.route.pop(0)
            else:break
        vec2=self.route[0]-self.position
        distance=float(np.linalg.norm(vec2))
        if len(self.route)==1 and distance<.81 and self.human:
            if self.station_start is None:
                self.station_start=self.frame
                self.strategy("站位校正","将脚下位置、胸口朝向和按钮接触分开判定")
            return self.align()
        if len(self.route)==1 and distance<.255 and not self.human:
            self.headline="制动并确认到站"
            return vec(0,0,0)
        # Smoothly drive into bends and turn in place if the next target is behind us.
        error=limit(math.atan2(vec2[1],vec2[0])-yaw)
        speed=.807 if self.human else .815
        speed*=clamp(1.19-abs(error)*.68,.068,1.)
        if len(self.route)==1:speed*=clamp(distance*1.5,.29,1.)
        elif distance<.55:speed*=.81
        if self.follow_slow>0:
            self.follow_slow-=1
            speed*=.4
        return vec(speed,0.,clamp(2.4*error,-1.05,1.05))

    def scan_panel(self):
        """Depth sweep of the button face. Only intersect the calibrated task-sensor group."""
        x,y=self.position
        direction=vec(1,0,0)
        idx=np.empty(1,np.int32)
        points=[]
        for sy in np.linspace(y-.58,y+.38,49):
            origin=vec(x+.05,sy,PANEL_Z)
            dist=mj.mj_ray(self.m,self.d,origin,direction,FACE,1,-1,idx)
            if 0.<dist<1.2 and idx[0]==self.switch_id:
                points.append([origin[0]+dist,sy])
        if len(points)<4:return None
        return np.median(points,axis=0)

    def diagnose(self):
        if self.mode=="manual":
            self.log("还未触发","手动调整站位后可以再按一次","alert")
            return
        # The policy does not inspect the disturbance type or the actuator lock.
        if self.arm_touch:
            self.diagnosis="hand"
            self.hand_retries+=1
            self.pitch_offset=-.02 if self.presses==1 else .036
            self.log("接触但行程不足",f"本次峰值 {self.attempt_peak*1000:.1f} mm，保持站位，收手再按","alert")
            return
        self.diagnosis="stance"
        if self.mode=="reach":
            self.log("右手未触及","对照策略保持原站位再次伸手","alert")
            return
        measured=self.scan_panel()
        if measured is None:
            self.aim_x+=.018
            self.log("未测到按键","小步接近后重新尝试","alert")
            return
        self.realigns+=1
        self.panel_reading=point(measured)
        self.recheck=self.frame
        self.aim_x=FINISH+clamp(measured[0]-PANEL_X+.006,-.22,.25)
        self.aim_y=clamp(measured[1]-PANEL_Y,-.24,.24)
        self.pitch_offset=0.
        delta=math.hypot(self.aim_x-self.position[0],self.aim_y-self.position[1])
        self.log("右手未触及",f"重新测距，脚下目标修正 {delta*100:.1f} cm 后再按","alert")

    def align(self):
        x,y=self.position
        yaw=self.heading
        self.step_id=4
        self.headline="让右手对准面板"
        self.note="先调整站位，再发出伸手动作"
        if self.recheck is not None and self.frame-self.recheck<44:
            self.headline="向面板重新靠近"
            self.ray=[point([x,y,PANEL_Z]),[*self.panel_reading,PANEL_Z],False]
        dx=self.aim_x-x
        dy=self.aim_y-y
        speed=float(np.linalg.norm(self.d.qvel[:2]))
        good=abs(dx)<.04 and abs(dy)<.065 and abs(yaw)<.124 and speed<.245
        self.hold=self.hold+1 if good else 0
        if self.hold>=5 and self.frame>=self.last_press+10:
            self.press_request=True
        elif self.frame-self.station_start>150 and abs(dx)<.075 and abs(dy)<.095 and self.frame>=self.last_press+10:
            self.press_request=True
        vx=clamp(2.6*dx-.055,-.295,.545)
        vy=clamp(2.33*dy,-.25,.25)
        return vec(vx*math.cos(yaw)+vy*math.sin(yaw),-vx*math.sin(yaw)+vy*math.cos(yaw),
                   clamp(-2.7*yaw,-.91,.91))

    def arm(self):
        if self.arm_start is None:
            self.arm_start=self.frame
            self.arm_touch=False
            self.attempt_peak=0.
            self.d.eq_active[self.latch]=self.lock_next
            if self.lock_next:
                self.log("弹簧锁定","本次伸手期间机构短暂卡滞","alert")
            self.lock_next=False
            self.presses+=1
            self.press_request=False
            self.hold=0
            self.strategy(f"第 {self.presses} 次伸手","右手触到开关且弹簧压入 9 mm 才算有效")
        age=self.frame-self.arm_start
        self.step_id=5
        self.headline="右手按下按钮" if self.pressed is None else "收回右手并站稳"
        self.note="监测手部真实接触、按钮行程和站立姿态"
        strength=blend(age/17.)*(1.-blend((age-27.)/16.))
        self.walker.arms[6:]=np.array([-1.155*strength,-.07-.026*strength,self.adjust*strength,
                                       (1.12+self.pitch_offset)*strength,0.])
        if age>=44:
            self.arm_start=None
            self.d.eq_active[self.latch]=False
            self.station_start=self.frame
            self.last_press=self.frame
            if self.pressed is not None:
                if self.walker.upright>.91:self.end(True,"到站并按下开关",f"最大行程 {self.peak*1000:.1f} mm，撤手后保持站立")
            elif self.mode!="manual" and self.presses>=self.max_presses:
                self.end(False,"未触发开关","已到面板，右手未在有效位置按下")
            else:
                self.diagnose()
        return vec(0.,0.,clamp(-self.heading,-.12,.12))

    def update(self):
        d=self.d
        if (self.challenge=="normal" or self.course) and self.barrier_frame is None and self.trigger<=self.position[0]<1.61:
            self.barrier(self.closure)
        self.place_gates()
        self.ray=None
        if self.mode=="manual":
            self.headline="手动驾驶"
            self.note="切回自动导航时会从当前位置继续"
            k=self.keys
            cmd=vec(.835*("w" in k)-.42*("s" in k),.385*(("q" in k)-("e" in k)),.998*(("a" in k)-("d" in k)))
        elif self.arm_start is None:cmd=self.nav()
        else:cmd=vec(0,0,0)
        if self.human and (self.arm_start is not None or self.press_request):
            cmd=self.arm()
        self.current_cmd=cmd
        d.xfrc_applied[1,1]=self.force if self.frame-self.bump_at<3 else 0.
        prev=self.position.copy()
        self.walker.advance(cmd)
        self.tip=d.qpos[:3].copy()
        self.travel+=float(np.linalg.norm(self.position-prev))
        self.max_pitch=max(self.max_pitch,math.degrees(math.acos(clamp(self.walker.upright,-1,1))))
        touch=False
        self.press_touch=False
        for a,b in d.contact.geom:
            if a in self.fence_ids or b in self.fence_ids:touch=True
            if self.human and ((a==self.switch_id and self.m.geom_bodyid[b]==self.hand_id) or
                               (b==self.switch_id and self.m.geom_bodyid[a]==self.hand_id)):
                self.press_touch=True
        if touch and not self.is_touching and self.frame-self.last_hit>6:
            self.hits+=1
            self.log("碰到路障","接触 MuJoCo 碰撞体","alert")
        self.is_touching=touch
        if touch:self.last_hit=self.frame
        self.blocked_ticks=self.blocked_ticks+1 if self.frame-self.last_hit<4 else max(0,self.blocked_ticks-2)
        if self.human and self.arm_start is not None:
            extent=float(d.joint("panel_press").qpos[0])
            self.peak=max(self.peak,extent)
            self.attempt_peak=max(self.attempt_peak,extent)
            self.arm_touch|=self.press_touch
            if self.press_touch and extent>=.009 and self.pressed is None:
                self.pressed=self.frame
                self.log("触发成功",f"右手接触，按钮压入 {extent*1000:.1f} mm","ok")
        dist=float(np.linalg.norm(self.target-self.position))
        if dist<.295 and self.walker.upright>.9:
            if self.reached is None:
                self.reached=self.frame
                self.log("进入终点区","检测制动和站姿","ok")
            self.arrived=True
            if not self.human and np.linalg.norm(d.qvel[:2])<.21:
                self.near+=1
                if self.near>=6:self.end(True,"已稳稳停在终点",f"行程 {self.travel:.2f} m，碰撞 {self.hits} 次")
            else:self.near=0
        else:self.near=0
        if not self.terminal:
            self.progress=clamp(1.-dist/FINISH,0.,1.)*(.81 if self.human else 1.)+(.13 if self.pressed is not None else 0.)
        self.risk=clamp(2.8*(1.-self.walker.upright)+(.8 if touch else 0.),0.,1.)
        if self.walker.upright<.53 or d.qpos[2] < (.435 if self.human else .086):
            self.fallen=True
            self.end(False,"失去平衡","姿态超过稳定范围，重来可以选择延后施力")
        if self.blocked_ticks>43 and self.mode!="manual":
            self.end(False,"被隔离栏拦住","路线已封闭，切换到反馈策略再试")
        if self.frame>=(2900 if self.mode=="manual" else 1160):
            self.end(False,"超过用时","尚未完成站位或目标动作")

    def state(self):
        distance=float(np.linalg.norm(self.target-self.position))
        speed=float(np.linalg.norm(self.d.qvel[:2]))
        status=[metric("目标距离",f"{distance:.2f}","m"),metric("速度",f"{speed:.2f}","m/s"),
                metric("碰撞",self.hits,"次"),metric("最大倾角",f"{self.max_pitch:.1f}","°")]
        if self.human and distance<1.35:
            status[1]=metric("按压峰值",f"{1000*self.peak:.1f}","mm",self.peak/.009)
        return dict(metrics=status,yaw=round(self.heading,3),route=[point(p) for p in self.route],
                    ray=self.ray,press=self.pressed is not None,arrived=self.arrived,
                    gate=self.barrier_frame is not None,canBlock=bool(self.position[0]<=1.62),
                    standing=not self.fallen,decision=self.decision,reading=self.view.get(1),
                    age=self.probe_age,probe=self.resampled,dropout=self.dropout,canScan=self.picked is None
                    and self.mode not in ("manual","direct","fixed") and not self.request_probe and not self.resampled,
                    alignment=self.realigns,handRetry=self.hand_retries,diagnosis=self.diagnosis,presses=self.presses)
