"""G1 piano tracks with moving arms, full-key onset accounting and per-hand changes."""
from __future__ import annotations
import math
import numpy as np

from .common import World,DT,clamp,metric
from .piano import Piano,KEYS
from .key_reach import KeyReach,aim,span,midi_name,HOME,ACTIVE,transfer
from .fingering import FIRST, LIMITS, compile_score, piece, travel

TASKS=("crossfade","nocturne","spectrum","midi")
MODES=("auto","manual","duet","direct","retry","anchor")


class Recital(Piano):
    title="双手移位演奏"
    agents="G1 · 双臂逆运动学 · 十指 · 全键行程检测"
    dist="用双臂移动手位，按黑键时向里伸手。每次发声都取自琴键的实际行程。"

    def __init__(self,seed=0,mode="auto",challenge="spectrum",payload=None):
        if type(seed) is not int or not 0<=seed<=9999 or mode not in MODES or challenge not in TASKS:
            raise ValueError("unexpected recital settings")
        title,step,score=piece(challenge,payload)
        super().__init__(seed=seed,mode=mode,challenge="clean")
        self.robot=KeyReach(self.m,self.d)
        self.name=title
        self.challenge=challenge
        self.step=step
        self.bpm=round(60/(2*DT*self.step),2)
        self.duration=max(t+d for t,n,d in score)+16
        self.start=FIRST
        self.original=score
        self.notes,self.transfers=compile_score(score)
        self.count=len(score)
        self.track=np.asarray(self.notes,dtype=int)
        self.lookup={}
        for i,(f,idx,dur) in enumerate(self.notes):self.lookup.setdefault(f,[]).append(i)
        self.moves={}
        for t,side,group in self.transfers:self.moves.setdefault(t,[]).append((side,group))
        self.matches=np.zeros(self.count,bool)
        self.finished=np.zeros(self.count,bool)
        self.sounding=np.zeros(88,bool)
        self.current_hands=[HOME,HOME]
        self.inflight=[None,None]
        self.planned=[HOME,HOME]
        self.wanted=[HOME,HOME]
        self.at=[aim(0),aim(1)]
        self.transitions=[0,0]
        self.black_hits=0
        self.skipped=sum(j<0 for t,j,d in self.notes)
        self.logs.clear()
        self.serial=0
        self.last_plan=""
        self.allow_jam=challenge=="crossfade" and mode not in ("manual","duet")
        self.faults={}
        if self.allow_jam:
            for bar,length in [(1,2),(4,6)]:
                eligible=[i for i,(f,j,dur) in enumerate(self.notes)
                          if bar*8*step<=f-FIRST<(bar+1)*8*step and j>=5]
                if eligible:self.faults[eligible[(seed if bar==1 else seed//4)%len(eligible)]]=length
        self.headline="自由移位" if self.free else self.name
        self.note="先选白键或黑键，再移动手位" if self.free else "双手在换位时先抬起，再落到下个键区"
        self.log("当前键区","每只手五个落点。黑键组没有键的位置显示为横线。","system")
        if not self.free:
            self.strategy("双臂换位" if mode!="anchor" else "固定两手",
                          f"《{title}》 · {self.count} 音，计划换位 {len(self.transfers)} 次")
            if self.skipped:
                self.log("有音符超出本次指法",f"{self.skipped} 音无法安排，仍计入漏音","alert")
        self.all_dof=np.array([self.m.joint(f"note{k}").dofadr[0] for k in range(21,109)])
        self.refresh()

    def refresh(self):
        self.mapping=span(0,self.current_hands[0])+span(1,self.current_hands[1])
        # Empty slots in black-key rows have no playable note. Keep a nearby passive
        # key for the ten-dimensional monitoring input, not for onset scoring.
        self.finger_ids=np.asarray([n-21 if n is not None else 0 for n in self.mapping])
        self.key_dof=self.all_dof[self.finger_ids]

    def details(self):
        music=dict(title=self.name,bpm=self.bpm,score=self.notes,notes=list(self.mapping),
                   keyNames=list(map(midi_name,self.mapping)),keyCodes=KEYS,step=self.step,first=self.start,
                   frames=self.duration,window=self.window,moving=True,pitches=self.original,
                   moves=self.transfers,skipped=self.skipped,limits=LIMITS)
        return dict(World.details(self),music=music)

    def control(self,action,value=None):
        if action=="position":
            if not self.free:return
            if (not isinstance(value,list) or len(value)!=3 or type(value[0]) is not int or
                value[0] not in (0,1) or type(value[1]) is not int or type(value[2]) is not bool):
                raise ValueError("bad keyboard position")
            side,index,black=value
            a,b=LIMITS[side]
            if not a<=index<=b:raise ValueError("out of reach")
            self.wanted[side]=(index,black)
            return
        was=self.free
        super().control(action,value)
        if was!=self.free:
            self.wanted=list(self.current_hands if self.free else self.planned)
            self.awaiting.clear()
            self.releases[:]=0
            self.manual_pulse[:]=0

    def move_hands(self,f):
        for side,g in self.moves.get(f,[]):
            self.planned[side]=g
            if not self.free and self.mode!="anchor":self.wanted[side]=g
        for side in (0,1):
            prev,dest=self.current_hands[side],self.wanted[side]
            action=self.inflight[side]
            if action is None and dest!=prev:
                n=travel(side,prev,dest)
                self.transitions[side]+=1
                self.inflight[side]=action=(f,n,aim(side,prev),aim(side,dest),dest)
                name=("左手" if side==0 else "右手")+("移向黑键" if dest[1] else "移向白键")
                self.log(name," · ".join(midi_name(k) for k in span(side,dest)))
                self.releases[side*5:side*5+5]=0
                for i in list(self.awaiting):
                    if self.notes[i][1]//5==side:del self.awaiting[i]
            if action is not None:
                t,n,start,end,goal=action
                a=min(1.,(f-t+1)/n)
                self.at[side]=transfer(start,end,a)
                if a>=1.:
                    self.current_hands[side]=goal
                    self.inflight[side]=None
                    self.refresh()

    def strike(self,n,f):
        self.actual+=1
        self.events.append([n,True])
        self.onsets.append([f,n])
        if n%12 in (1,3,6,8,10):self.black_hits+=1
        if self.free:return
        valid=[i for t in range(f-self.window,f+self.window+1) for i in self.lookup.get(t,())
               if not self.matches[i] and self.original[i][1]==n]
        if not valid:
            self.out_of_time+=1
            self.log("额外按键",midi_name(n),"alert")
            return
        i=min(valid,key=lambda i:abs(self.notes[i][0]-f))
        self.matches[i]=True
        self.hit+=1
        self.deltas.append(abs(self.notes[i][0]-f)*40)
        if i in self.stalled:
            self.log("补到这一音",midi_name(n)+f" · 晚 {self.deltas[-1]} ms","ok")
            self.recover.append(i)
        if self.first_miss is not None and f>self.first_miss:
            self.first_reentry=f
            self.gaps.append((f-self.first_miss)*40)
            self.log("按拍回来",f"错过后 {self.gaps[-1]} ms","ok")
            self.first_miss=None
            self.last_feedback=f

    def plan(self,f):
        for i in list(self.awaiting):
            t,j,length=self.notes[i]
            if self.matches[i] or self.awaiting[i]:
                self.releases[j]=max(self.releases[j],t+length,f+1)
                del self.awaiting[i]
            elif f-t>(10 if self.mode=="retry" else (0 if self.mode=="direct" else self.window)):
                self.releases[j]=0
                del self.awaiting[i]
            else:self.releases[j]=f+1
        for i in self.lookup.get(f,()):
            _,j,length=self.notes[i]
            if j<0:continue
            self.targeted.append(j)
            if self.mode=="duet" and j>=5:continue
            self.awaiting[i]=False
            self.releases[j]=f+1
            lag=self.want_jam or self.faults.get(i)
            if lag:
                self.want_jam=0
                self.lock_until[j]=f+lag
                self.injected+=1
                self.stalled.append(i)
                self.log("指令阻塞",f"{midi_name(self.original[i][1])} · {40*lag} ms","alert")
                self.last_feedback=f
                self.risk=1.
        for i in self.lookup.get(f-self.window-1,()):
            if self.matches[i]:continue
            self.failed.append(i)
            self.first_miss=self.notes[i][0]
            self.first_reentry=None
            self.last_feedback=f
            self.log("错过窗口",midi_name(self.original[i][1])+" · 保留后面的节拍","alert")

    def update(self):
        f=self.frame+1
        self.events=[]
        self.targeted=[]
        self.move_hands(f)
        if not self.free:self.plan(f)
        manual=np.array([name in self.keys for name in KEYS])|(self.manual_pulse>=f)
        order=manual if self.free else (self.releases>f)|manual
        # During a transfer suppress the hand until the fingers have arrived.
        for j,n in enumerate(self.mapping):
            if n is None or self.inflight[j//5] is not None:order[j]=False
        self.intended=order.astype(float)
        self.last_order=self.intended.copy()
        self.last_order[self.lock_until>f]=0.
        self.robot.drive(self.player,self.at,self.last_order)
        new=np.where(self.sounding,self.player.values>.018,self.player.values>=ACTIVE)
        for j in np.flatnonzero(new!=self.sounding):
            if new[j]:self.strike(int(j+21),f)
            else:self.events.append([int(j+21),False])
        self.sounding=new
        self.active=np.array([bool(key and new[key-21]) for key in self.mapping])
        for i in self.awaiting:
            if self.active[self.notes[i][1]]:self.awaiting[i]=True
        tilt=math.degrees(math.acos(clamp(float(self.d.xmat[1,8]),-1.,1.)))
        self.worst=max(self.worst,tilt)
        self.max_travel=max(self.max_travel,float(np.linalg.norm(self.d.qpos[:2])))
        self.risk*=.90
        self.progress=f/self.duration
        if self.worst>28. or self.d.qpos[2]<.57:
            self.fall=True
            self.end(False,"站立失稳","躯干离开演奏范围")
        if self.free:
            self.headline="自由移位"
            self.note="调整左右手位后弹奏。横线代表该指下方没有黑键。"
            if f>=9000:self.end(True,"演奏结束",f"共弹奏 {self.actual} 个音")
            return
        moving=any(x is not None for x in self.inflight)
        if f<self.start and not moving:self.step_id=0
        elif f-self.last_feedback<15:self.step_id=2 if self.first_miss else 3
        elif f>=self.duration-self.step:self.step_id=4
        else:self.step_id=1
        self.headline="抬手换位" if moving else self.name
        self.note="你负责右手的橙色音符" if self.mode=="duet" else f"已移位 {sum(self.transitions)} 次 · 实际按下 {self.black_hits} 个黑键"
        if f>=self.duration:
            f1=2.*self.hit/max(1,self.actual+self.count)
            self.end(f1>=.90,"演奏结束",f"命中 {self.hit}/{self.count} 音 · F1 {100*f1:.1f}% · 最大倾角 {self.worst:.1f}°")

    def state(self):
        state=super().state()
        if self.free:
            state["metrics"]=[metric("已弹",self.actual,"音"),metric("黑键",self.black_hits,"音"),
                              metric("换位次数",sum(self.transitions),"次"),state["metrics"][-1]]
        state["registers"]=dict(mapping=self.mapping,current=self.current_hands,wanted=self.wanted,
            moving=[v is not None for v in self.inflight],active=(np.flatnonzero(self.sounding)+21).tolist(),
            changes=sum(self.transitions),black=self.black_hits,skipped=self.skipped)
        return state
