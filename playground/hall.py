"""Interactive indoor routes on a shared, editable map for G1 and Go2.

Static floor plan and odometry are given. New boxes are inserted in the physical
world and have to be measured. A* receives remembered occupancies only.
"""
from __future__ import annotations
import heapq
import math
from functools import lru_cache

import mujoco as mj
import numpy as np

from .common import (World,body,box,cyl,vec,point,metric,clamp,limit,DT,xml_model,
                     INK,GREEN,ORANGE,STEEL,BLUE,CREAM,WHITE,METAL,CERAMIC)
from .locomotion import Walker,locomotion_xml
from .quadruped import Quadruped,go2_xml
from .legs import plant

NX,NY=7,5
CELL=1.58
START=14
FINISH=20
N=NX*NY
COUNT=14
QUEST=(2,32,FINISH)
HUES=("08a688","ef733d","437ed0")
NAMES=("青色","橙色","蓝色")
TASKS=("hall","search","studio")
MODES=("auto","direct","manual")
EDIT=("obstacle","target")
RANGE=np.array([0,0,0,0,1,0],np.uint8)
LANDMARK=np.array([0,0,0,0,1,1],np.uint8)
SIGHT=2.86


def loc(i):
    return vec((i%NX)*CELL,(NY//2-i//NX)*CELL)


CENTERS=np.stack([loc(i) for i in range(N)])


def cell(p):
    x=int(clamp(round(p[0]/CELL),0,NX-1))
    y=int(clamp(NY//2-round(p[1]/CELL),0,NY-1))
    return y*NX+x


def neighbors(i):
    if i%NX<NX-1:yield i+1
    if i>=NX:yield i-NX
    if i//NX<NY-1:yield i+NX
    if i%NX>0:yield i-1


def route(start,target,blocked):
    """Minimum grid length, then fewer bends. Every edge is a cardinal unit."""
    if start==target:return [start]
    if start in blocked or target in blocked:return []
    if not 0<=start<N or not 0<=target<N:return []
    best={}
    order=0
    work=[(0.,0.,order,start,None,(start,))]
    while work:
        _,g,_,i,prev,path=heapq.heappop(work)
        if i==target:return list(path)
        if g>best.get((i,prev),float("inf")):continue
        for j in neighbors(i):
            if j in blocked or j in path:continue
            step=j-i
            score=g+1.+(.02 if prev and prev!=step else 0.)
            if score>=best.get((j,step),float("inf")):continue
            best[j,step]=score
            h=abs(j%NX-target%NX)+abs(j//NX-target//NX)
            order+=1
            heapq.heappush(work,(score+h,score,order,j,step,(*path,j)))
    return []


def bends(chain):
    return [v for i,v in enumerate(chain) if i==0 or i==len(chain)-1 or 2*v!=chain[i-1]+chain[i+1]]


def floor(node):
    width=NX*CELL
    depth=NY*CELL
    x0=(NX//2)*CELL
    box(node,[x0,0,-.09],[width+.57,depth+.57,.172],"adbbb9")
    for i in range(N):
        x,y=CENTERS[i]
        box(node,[x,y,-.023],[CELL-.014,CELL-.014,.044],("e6ebe4","e1e8e3")[i%2])
        for a,b in ((-.69,-.69),(.69,.69)):
            box(node,[x+a,y+b,.001],[.091,.014,.002],"b0c2bc")
            box(node,[x+a,y+b,.001],[.014,.091,.002],"b0c2bc")
    for sign in (-1,1):
        y=sign*(depth*.5+.064)
        x=x0+sign*(width*.5+.064)
        h=.33 if sign==-1 else .57
        for pos,dims in (([x0,y,h*.5],[width+.27,.134,h]),([x,0,h*.5],[.134,depth,h])):
            box(node,pos,dims,"789292",solid=True,group=4)
            box(node,[*pos[:2],h+.017],[dims[0]+.023,dims[1]+.023,.034],WHITE)
        for z in (1.5,4.5,7.5):
            box(node,[z,y,.18],[.26,.157,.36],INK)
            box(node,[z,y,.31],[.27,.168,.08],ORANGE)
        for x in (-.42,width-1.16):plant(node,[x,y+sign*.58,0],1.24)
    for k in range(9):
        w=.78 if k%3 else .52
        box(node,[.74+k*1.035,4.44,w/2],[1.007,.64,w],"b29374")
        box(node,[.74+k*1.035,4.44,w+.016],[1.03,.66,.04],CREAM)
    for i in range(5):
        box(node,[-.19,i*.122-.244,.002],[.044,.079,.003],"8da7a0")
    for d in (-1,1):
        box(node,[.047,d*.068,.002],[.285,.046,.003],"57958b",euler=[0,0,-d*.52])


def crate(node,k):
    b=body(node,f"crate{k}",[0,0,-4.],mocap=True)
    box(b,[0,0,.326],[1.014,1.014,.652],"de9954",solid=True,name=f"collider{k}",group=4)
    for z in (.081,.548):box(b,[0,0,z],[1.047,1.047,.057],"af7343")
    box(b,[0,0,.655],[1.022,1.022,.03],"efbb75")
    for side in (-1,1):
        box(b,[side*.277,0,.677],[.067,1.028,.014],"526d70")
        for s in (-1,1):box(b,[side*.277,s*.526,.339],[.067,.014,.654],"526d70")
        box(b,[side*.519,0,.325],[.023,.32,.21],WHITE)
        for j in range(6):
            box(b,[side*.534,-.093+j*.034,.329],[.015,.012,.123],INK)
    box(b,[0,0,.68],[.228,.356,.012],WHITE)
    for side in (-1,1):box(b,[0.,side*.037,.689],[.142,.026,.007],INK,euler=[0,0,side*.56])


def pad(node,k):
    b=body(node,f"goal{k}",[0,0,-3.],mocap=True)
    color=HUES[k]
    cyl(b,[0,0,.006],.467,.009,color,name=f"spot{k}",group=5)
    cyl(b,[0,0,.013],.383,.005,WHITE)
    cyl(b,[0,0,.017],.301,.005,color)
    for i in range(k+1):
        box(b,[.0,(i-.5*k)*.112,.024],[.28,.048,.006],WHITE)
    for sign in (-1,1):
        box(b,[0,sign*.617,.003],[.21,.031,.004],color)
        box(b,[sign*.617,0,.003],[.031,.21,.004],color)


@lru_cache(maxsize=2)
def board(robot):
    if robot not in ("go2","g1"):raise ValueError("unknown body")
    xml=go2_xml() if robot=="go2" else locomotion_xml("g1")
    node=xml.find("worldbody")
    floor(node)
    for i in range(COUNT):crate(node,i)
    for i in range(3):pad(node,i)
    return xml_model(xml)


def custom(board):
    if not isinstance(board,list) or not 1<=len(board)<=COUNT+1:raise ValueError("invalid map length")
    if any(type(t) is not int or not 0<=t<N for t in board):raise ValueError("unknown tile")
    goal=board[0]
    cells=board[1:]
    if len(set(board))!=len(board) or START in cells or not route(START,goal,set(cells)):
        raise ValueError("unreachable map")
    return sorted(cells),[goal],0


def generate(seed,task):
    if task=="studio":return [],[FINISH],0
    pool=[i for i in range(N) if i not in QUEST and i//NX!=2 and i!=NX and i!=3*NX]
    rng=np.random.default_rng(seed)
    occupied=[0,5,8,25,26,29,33]
    if seed:
        occupied=[]
        for tile in rng.permutation(pool):
            new=occupied+[int(tile)]
            if all(route(START,goal,set(new)|{17}) for goal in QUEST):
                occupied=new
                if len(new)==7:break
    if task=="search":
        marks=list(map(int,rng.permutation(QUEST))) if seed else [QUEST[1],QUEST[0],FINISH]
        return occupied,marks,seed%3
    return occupied,[FINISH],0


class Hall(World):
    camera=dict(eye=[6.6,-11.45,11.63],look=[4.74,0,.17],radius=13,near=.025,scale=1.55,
                follow=[-1.9,-2.48,1.83],close=[.9,-1.84,1.19],ground=-.122,top=14.9)
    agents="A* · 窄视野测距 · 速度控制"
    steps=["出发","观察","绕行","入站","停稳"]

    def __init__(self,scene="go2",seed=0,mode="auto",challenge="hall",grid=None):
        if type(seed) is not int or not 0<=seed<=9999 or mode not in MODES or challenge not in TASKS:
            raise ValueError("invalid map")
        super().__init__(board(scene),scene,seed,mode)
        self.human=scene=="g1"
        self.auto_mode=mode if mode!="manual" else "auto"
        self.walker=(Walker if self.human else Quadruped)(scene,self.m,self.d)
        self.tip=self.d.qpos[:3].copy()
        self.challenge=challenge
        self.search=challenge=="search"
        self.title=("G1" if self.human else "Go2")+(" 找色标" if self.search else " 自定义路线")
        if grid is not None and challenge!="studio":raise ValueError("map only available for studio")
        initial,self.marks,self.color=custom(grid) if grid is not None else generate(seed,challenge)
        self.memory=set(initial)
        self.landmarks=sorted(self.marks)
        self.observed={}
        self.map_initial=sorted(initial)
        self.replans=0
        self.route=[]
        self.scanned=set()
        self.aim=None
        self.enabled=challenge=="hall"
        self.true_cells=initial+[-1]*(COUNT-len(initial))
        self.slots=[self.m.body("crate"+str(i)).mocapid[0] for i in range(COUNT)]
        self.lights=[self.m.body("goal"+str(i)).mocapid[0] for i in range(3)]
        self.colliders=set(np.where(self.m.geom_group==4)[0].tolist())
        self.plates=[self.m.geom("spot"+str(i)).id for i in range(3)]
        self.index=np.zeros(1,np.int32)
        self.length=0.
        self.near=0
        self.arrived=False
        self.hits=0
        self.last_hit=-30
        self.bump_at=-10
        self.force=0.
        self.max_tilt=0.
        self.fallen=False
        self.ray=None
        self.highlight=-1
        self.spin=0
        self.moved=0
        self.current_cmd=vec(0,0,0)
        self.place()
        if not self.search:self.observed[self.marks[0]]=0
        self.goal=self.marks[0] if not self.search else None
        self.update_plan()
        self.headline="先找"+NAMES[self.color]+"地标" if self.search else "选好路线，准备起步"
        self.note="在下方地图中点击格子，或用 W / A / S / D 自己开。"
        self.task_text="找到"+NAMES[self.color]+"标记并在中心站稳" if self.search else "走到青色标记并站稳"
        self.log("接收任务",self.task_text,"system")

    @property
    def position(self):return self.d.qpos[:2]

    @property
    def heading(self):return self.walker.heading

    def details(self):
        return super().details() | dict(geometry="hall-"+self.scene,mapGrid=[NX,NY],objective=self.task_text)

    def place(self):
        for i,c in enumerate(self.true_cells):
            self.d.mocap_pos[self.slots[i]]=(*CENTERS[c],0.) if c>=0 else (0.,0.,-4.-i)
        for i,c in enumerate(self.marks):self.d.mocap_pos[self.lights[i]]=(*CENTERS[c],0.)
        mj.mj_fwdPosition(self.m,self.d)

    def obstacle(self,value,automatic=False):
        if type(value) is not int or not 0<=value<N:raise ValueError("unknown cell")
        exists=value in self.true_cells
        nearby=np.linalg.norm(CENTERS[value]-self.position)<1.24
        if value in self.marks or nearby or (not exists and -1 not in self.true_cells):
            if not automatic:self.log("暂时不能放置","避开身体、地标和满载货架","alert")
            return False
        blocked={v for v in self.true_cells if v>=0}
        if exists:blocked.remove(value)
        else:blocked.add(value)
        if (START in blocked or not all(route(cell(self.position),q,blocked) and route(START,q,blocked)
                                        for q in self.landmarks)):
            if not automatic:self.log("需要保留通路","这次放置会封死一处目的地","alert")
            return False
        if exists:self.true_cells[self.true_cells.index(value)]=-1
        else:self.true_cells[self.true_cells.index(-1)]=value
        self.place()
        self.intervene("移走货箱" if exists else "临时货箱落位","第 "+str(value+1)+" 格 · "+(
                       "更新起点地图" if self.frame==0 else "只有在视野内才会更新地图"),ticks=37)
        if self.frame==0:
            self.memory=blocked
            self.update_plan()
        return True

    def target(self,value):
        if type(value) is not int or not 0<=value<N:raise ValueError("invalid target")
        if self.search:
            self.log("找色标任务","地标位置固定，请换到编辑路线情境修改目的地","alert")
            return
        if not route(cell(self.position),value,set(self.true_cells)) or not route(START,value,set(self.true_cells)):
            self.log("目的地不可达","选择货箱以外的地面","alert")
            return
        self.goal=value
        self.marks=self.landmarks=[value]
        self.observed={value:0}
        self.arrived=False
        self.near=0
        self.place()
        self.memory.discard(value)
        self.intervene("新目的地","改去第 "+str(value+1)+" 格","system",30)
        self.update_plan(True)

    def update_plan(self,changed=False):
        start=cell(self.position)
        options=[self.goal] if self.goal is not None else [i for i in self.landmarks if i not in self.observed]
        paths=[route(start,goal,self.memory) for goal in options]
        valid=[p for p in paths if p]
        if not valid:
            self.route=[]
            self.aim=None
            return
        best=min(valid,key=lambda path:(len(path),len(bends(path)),path[-1]))
        self.aim=best[-1]
        points=bends(best)
        if len(points)>1 and np.linalg.norm(self.position-CENTERS[start])<.58:points=points[1:]
        elif len(points)>1 and np.dot(CENTERS[points[1]]-self.position,CENTERS[start]-self.position)<0:
            points=points[1:]
        self.route=points
        if changed:
            self.replans+=1
            self.log("重算航点",f"第 {self.replans} 次 · 还需走 {len(best)-1} 格","ok")

    def look(self):
        pos=self.position
        h=self.heading
        origin=vec(pos[0],pos[1],.397 if self.human else .253)
        changed=False
        self.scanned=set()
        view=((CENTERS-pos)**2).sum(axis=1)
        for i in np.where(view<SIGHT**2)[0].tolist():
            diff=CENTERS[i]-pos
            length=math.sqrt(view[i])
            bearing=limit(math.atan2(diff[1],diff[0])-h)
            if length>.32 and abs(bearing)>.86:continue
            if length>.02:
                beam=vec(*diff,0.)/length
                extent=mj.mj_ray(self.m,self.d,origin,beam,RANGE,1,-1,self.index)
                # A closer box can occlude a cell. Do not mark the hidden centre as empty.
                expected=length-.507/max(abs(beam[0]),abs(beam[1]))
                if extent>=0 and extent<length and abs(extent-expected)>.03:continue
                blocked=extent>=0 and extent<=length+.002
            else:blocked=False
            self.scanned.add(i)
            if self.mode!="direct" and blocked!=(i in self.memory):
                if blocked:self.memory.add(i)
                else:self.memory.discard(i)
                changed=True
                self.ray=[point(origin),point(origin+beam*extent if blocked else vec(*CENTERS[i],origin[2])),blocked]
                self.highlight=self.frame+19
                self.log("看见新障碍" if blocked else "通道重新打开",f"测距更新第 {i+1} 格")
            if self.search and i in self.landmarks and i not in self.observed and length<2.34:
                direction=vec(*diff,.008-origin[2])
                direction/=np.linalg.norm(direction)
                extent=mj.mj_ray(self.m,self.d,origin,direction,LANDMARK,1,-1,self.index)
                gid=int(self.index[0])
                if extent>0 and gid in self.plates:
                    seen=self.plates.index(gid)
                    self.observed[i]=seen
                    if seen==self.color:self.goal=i
                    self.ray=[point(origin),point(origin+direction*extent),False]
                    self.highlight=self.frame+16
                    self.log("找到目标" if seen==self.color else "记住地标",
                             f"第 {i+1} 格 · {NAMES[seen]}","ok" if seen==self.color else "system")
                    changed=True
        if changed:self.update_plan(True)

    def control(self,action,value=None):
        if action=="keys":
            super().control(action,value)
            if self.keys.intersection("wasdqe") and self.mode!="manual":self.control("manual")
        elif action=="manual":
            self.mode="manual"
            self.spin=0
            self.strategy("手动驾驶","按 W 和 S 前后，A 和 D 转向，Q 和 E 平移")
        elif action=="auto":
            self.mode=self.auto_mode
            self.keys.clear()
            self.update_plan(True)
            self.strategy("交还导航","按当前记忆从最近格继续")
        elif action=="scan":
            if not self.spin:
                self.spin=154
                self.intervene("转身复查","原地转动，更新地图内的障碍记录","system",32)
        elif action=="bump" and self.frame-self.bump_at>=10:
            self.bump_at=self.frame
            self.force=(55. if self.human else 32.)*(1 if self.num_interventions%2==0 else -1)
            self.intervene("横向冲击",f"{abs(self.force):.0f} N × 120 ms")
        elif action in EDIT:getattr(self,action)(value)

    def nav(self):
        if self.frame<17:return vec(0,0,0)
        if self.spin:
            self.spin-=1
            if not self.spin:self.update_plan(True)
            self.headline="转身检查周围"
            self.note="实测视野覆盖前方约 99°"
            return vec(0.,0.,1.04)
        if not self.route:
            self.headline="当前记忆中没有通路"
            self.note="调转身体更新地图，或者移走一处货箱。"
            if self.frame%15==0:self.update_plan()
            return vec(0.,0.,.81)
        p=self.position
        while len(self.route)>1 and np.linalg.norm(CENTERS[self.route[0]]-p)<.265:self.route.pop(0)
        diff=CENTERS[self.route[0]]-p
        dist=float(np.linalg.norm(diff))
        arrived=len(self.route)==1 and dist<.236
        if self.goal is None:
            self.headline="寻找"+NAMES[self.color]+"地标"
            self.note=f"已辨认 {len(self.observed)} / 3 处 · 下一站第 {self.aim+1} 格"
        else:
            self.headline="减速并站稳" if arrived else "前往"+NAMES[self.color]+"终点"
            self.note=f"朝第 {self.aim+1} 格前进 · 剩余 {len(self.route)} 个航点"
        if arrived:return vec(0.,0.,.42 if self.goal is None else 0.)
        error=limit(math.atan2(diff[1],diff[0])-self.heading)
        speed=.818 if self.human else .858
        speed*=clamp(1.15-abs(error)*1.07,0.,1.)
        if len(self.route)==1:speed*=clamp(dist*1.38,.22,1.)
        elif dist<.7:speed*=clamp(dist*1.65,.44,1.)
        return vec(speed,0.,clamp(2.52*error,-1.05,1.05))

    def update(self):
        w=self.walker
        p=self.position.copy()
        if self.enabled and p[0]>.94 and self.frame>28:
            self.enabled=False
            if 17 not in self.true_cells:self.obstacle(17,True)
        if self.frame>self.highlight:self.ray=None
        if self.frame>=2 and self.frame%2==0:self.look()
        if self.mode=="manual":
            k=self.keys
            self.headline="手动驾驶"
            self.note=self.task_text
            cmd=vec(.86*("w" in k)-.41*("s" in k),.34*(("q" in k)-("e" in k)),.97*(("a" in k)-("d" in k)))
        else:cmd=self.nav()
        self.current_cmd=cmd
        self.d.xfrc_applied[1,1]=self.force if self.frame-self.bump_at<3 else 0.
        w.advance(cmd)
        self.tip=self.d.qpos[:3].copy()
        self.length+=float(np.linalg.norm(self.position-p))
        self.max_tilt=max(self.max_tilt,math.degrees(math.acos(clamp(w.upright,-1.,1.))))
        contact=any(int(gid) in self.colliders for gid in self.d.contact.geom.ravel())
        if contact:
            if self.frame-self.last_hit>6:
                self.hits+=1
                self.log("碰到边界或货箱","可回退到碰撞前尝试其他路线","alert")
            self.last_hit=self.frame
        self.moved=self.moved+1 if self.frame-self.last_hit<4 else max(0,self.moved-2)
        close=self.goal is not None and np.linalg.norm(CENTERS[self.goal]-self.position)<.30
        self.near=self.near+1 if close and w.upright>.92 and np.linalg.norm(self.d.qvel[:2])<.23 else 0
        self.arrived=bool(close)
        self.step_id=(4 if close else 3 if self.aim is not None and np.linalg.norm(CENTERS[self.aim]-self.position)<1.7
                      else 2 if self.replans else int(self.frame>35))
        self.progress=self.step_id/5
        self.risk=clamp(max(1. if contact else 0.,3*(1.-w.upright)),0.,1.)
        if self.near>=6:
            self.end(True,"到达"+NAMES[self.color]+"地标",f"行走 {self.length:.2f} m · 重算 {self.replans} 次 · 碰撞 {self.hits} 次")
        if w.upright<.54 or self.tip[2]<(.44 if self.human else .086):
            self.fallen=True
            self.end(False,"失去平衡","碰撞或侧推过大，尝试降低操作频率")
        if self.moved>37 and self.mode!="manual":self.end(False,"前方通道受阻","先回退，再切到手动驾驶绕开障碍")
        if self.frame>=(3400 if self.mode=="manual" else 2350):
            self.end(False,"超出探索时长","改变一些货箱位置，再试一次")

    def state(self):
        here=cell(self.position)
        distance=np.linalg.norm(CENTERS[self.aim]-self.position) if self.aim is not None else None
        metrics=[metric("下一站","—" if distance is None else f"{distance:.2f}","m"),
                 metric("已行走",f"{self.length:.2f}","m"),metric("路径重算",self.replans,"次"),metric("碰撞",self.hits,"次")]
        return dict(metrics=metrics,yaw=round(self.heading,3),ray=self.ray,press=False,
            canBlock=False,canScan=self.mode not in ("direct","manual") and not self.spin,
            arrived=self.arrived,standing=not self.fallen,gate=False,route=[point(CENTERS[i]) for i in self.route],
            hall=dict(cells=sorted(i for i in self.true_cells if i>=0),memory=sorted(self.memory),
                      viewed=sorted(self.scanned),known={str(i):c for i,c in self.observed.items()},
                      marks=self.landmarks,want=self.color,here=here,aim=self.aim,goal=self.goal,hits=self.hits,
                      route=self.route,search=self.search,cell=CELL,tilt=round(self.max_tilt,2),
                      speed=round(float(np.linalg.norm(self.d.qvel[:2])),3)))
