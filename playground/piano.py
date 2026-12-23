"""Original miniatures, physical MIDI edges, note matching and recovery under a beat budget."""
from __future__ import annotations
import math

import numpy as np
import mujoco as mj

from .common import World, point, metric, clamp, DT
from .instrument import Pianist, rig, FINGERS, ACTIVE, yt, BOARD, LEVEL

KEYS="asdfghjkl;"
KEY_NAMES=("C3","D3","E3","F3","G3","C5","D5","E5","F5","G5")
# Each digit is an index into the five right-hand fingers, '-' is an eighth rest.
# Left-hand dyads and the two upper voices were written for this demo.
SCORES={
    "normal":("远岸",8,[
        ("04","0-234-2-"),("13","1-320-1-"),("02","2-42310-"),("14","1-3-4---"),
        ("03","3-210-2-"),("13","1-320-1-"),("04","420-2-10"),("02","0-------")]),
    "pulse":("跳格",6,[
        ("04","02420242"),("13","13130313"),("02","20123210"),("03","320-1-3-"),
        ("04","02420242"),("13","43423120"),("02","23120123"),("04","420-0---")]),
    "slow":("留白",11,[
        ("02","0---2---"),("03","3-2-1---"),("14","1---4---"),("04","4-2-0---"),
        ("03","3---2-1-"),("04","0-------")]),
}


def arranged(phrase):
    if (not isinstance(phrase,dict) or set(phrase)!={"columns","step"} or
        type(phrase["step"]) is not int or phrase["step"] not in (6,8,10,12)):
        raise ValueError("unsupported tempo")
    cols=phrase["columns"]
    if (not isinstance(cols,list) or len(cols)!=16 or
        not all(type(mask) is int and 0<=mask<1024 for mask in cols) or not any(cols)):
        raise ValueError("expected two bars of ten-key notes")
    step=phrase["step"]
    events=[(32+i*step,j,step-2) for i,mask in enumerate(cols) for j in range(10) if mask&(1<<j)]
    return "我的乐句",step,40+len(cols)*step,events


def score(title):
    name,step,rows=SCORES.get(title,SCORES["normal"])
    result=[]
    start=32
    span=8*step
    for b,(low,high) in enumerate(rows):
        for j,v in enumerate(low):
            if title=="pulse":
                result.append((start+b*span+step*4*j,int(v),step+2))
            else:
                result.append((start+b*span,int(v),step*3))
                if j==1:result.append((start+b*span+4*step,int(v),2*step))
        for i,v in enumerate(high):
            if v=="-":continue
            end=i+1
            while end<len(high) and high[end]=="-":end+=1
            length=min(max(3,step-2),6)+(end-i-1)*step
            result.append((start+b*span+i*step,5+int(v),min(step*4,length)))
    result.sort()
    return name,step,start+len(rows)*span+8,result


class Piano(World):
    title="双手弹琴与节拍恢复"
    agents="G1 · 双手十指 · 琴键行程检测"
    dist="锁住下一音，比较追补与按拍重新加入。手动时可按住多个键弹和弦。"
    steps=("预备","弹奏","处理漏音","重新合拍","收尾")
    trail=False
    learn_name="keys"

    def __init__(self,scene="piano",seed=0,mode="auto",challenge="normal",**kwargs):
        super().__init__(rig(False),scene,seed,mode)
        self.player=Pianist(self.m,self.d,False)
        self.camera=dict(eye=[1.32,-1.25,1.52],look=[.236,0,.875],radius=2.84,near=.007,scale=.515,
                         close=[.312,-.51,.494],follow=[.004,.012,.747],ground=-.122)
        self.name,self.step,self.duration,self.notes=(arranged(kwargs.get("phrase")) if challenge=="custom" else score(challenge))
        self.start=32
        self.bpm=round(60./(DT*2*self.step),1)
        self.challenge=challenge
        self.track=np.asarray(self.notes,dtype=int)
        self.count=len(self.notes)
        self.lookup={}
        for i,(f,idx,dur) in enumerate(self.notes):
            self.lookup.setdefault(f,[]).append(i)
        self.active=np.zeros(10,dtype=bool)
        self.finished=np.zeros(self.count,dtype=bool)
        self.matches=np.zeros(self.count,dtype=bool)
        self.last_order=np.zeros(10)
        self.finger_ids=np.asarray(FINGERS)-21
        self.key_dof=np.asarray([self.m.joint(f"note{n}").dofadr[0] for n in FINGERS])
        self.intended=np.zeros(10)
        self.releases=np.zeros(10,dtype=np.int64)
        self.down=np.zeros(10,dtype=int)
        self.manual_pulse=np.zeros(10,dtype=int)
        self.awaiting={}
        self.lock_until=np.zeros(10,dtype=np.int64)
        self.want_jam=0
        self.events=[]
        self.onsets=[]
        self.deltas=[]
        self.gaps=[]
        self.out_of_time=0
        self.late=0
        self.actual=0
        self.hit=0
        self.bends=[]
        self.first_miss=None
        self.first_reentry=None
        self.injected=0
        self.worst=0.
        self.max_travel=0.
        self.fall=False
        self.stalled=[]
        self.targeted=[]
        self.failed=[]
        self.recover=[]
        self.gating=""
        self.window=2
        self.auto_mode=mode if mode!="manual" else "auto"
        self.free=mode=="manual"
        self.allow_jam=challenge not in ("clean","custom") and mode not in ("manual","duet")
        self.faults={}
        if self.allow_jam:
            # One recoverable transient and one mechanical delay beyond the scoring window.
            for bar,delay in ((1,2),(3,6)):
                eligible=[i for i,(t,z,_) in enumerate(self.notes) if z>=5 and bar*8*self.step<=t-self.start<(bar+1)*8*self.step]
                if eligible:
                    n=eligible[self.seed%len(eligible)]
                    self.faults[n]=delay
        self.headline="自由演奏" if self.free else "准备合奏" if self.mode=="duet" else self.name
        self.note="左手 A S D F G，右手 H J K L ;" if self.free else "手指压下琴键后发声"
        self.strategy("固定手位","左手 C3–G3，右手 C5–G5")
        if not self.free:
            self.log("曲谱就绪",f"《{self.name}》 · {self.bpm:g} BPM · {self.count} 个音","system")
        self.tip=[.364,0,LEVEL]
        self.last_feedback=-80
        self.expecting=[]

    def details(self):
        return dict(super().details(),music=dict(title=self.name,bpm=self.bpm,score=self.notes,
                  keyNames=KEY_NAMES,notes=FINGERS,keyCodes=KEYS,step=self.step,first=self.start,
                  frames=self.duration,window=self.window))

    def control(self,action,value=None):
        if action=="keys":
            # Keep short user taps alive for a minimum of two frames over an SSH connection.
            for j,k in enumerate(KEYS):
                if k in value and k not in self.keys:self.manual_pulse[j]=self.frame+2
            super().control(action,value)
        elif action=="hit" and isinstance(value,int) and 0<=value<10:
            self.manual_pulse[value]=self.frame+4
        elif action in ("miss","lag") and not self.free:
            self.want_jam=6 if action=="miss" else 2
            self.intervene("下一音将延迟",f"阻塞时长 {round(self.want_jam*DT*1000)} ms")
        elif action=="manual":
            self.mode="manual"
            self.free=True
            self.headline="自由演奏"
            self.note="键盘或下方琴键可同时按下多个音"
            self.awaiting={}
            self.releases[:]=0
            self.strategy(self.headline,self.note)
        elif action=="auto" and self.frame<self.duration-13:
            self.free=False
            self.mode=self.auto_mode
            self.keys.clear()
            self.strategy("按当前节拍加入",self.name)

    def trigger_fault(self,i,length,f):
        _,j,_=self.notes[i]
        self.lock_until[j]=f+length
        self.injected+=1
        self.stalled.append(i)
        self.log("指令阻塞",f"{KEY_NAMES[j]} · {length*40} ms","alert")
        self.last_feedback=f
        self.risk=1.

    def mark(self,n,f):
        j=FINGERS.index(n)
        self.actual+=1
        self.onsets.append([int(f),int(n)])
        self.events.append([int(n),True])
        if self.free:return
        valid=[i for t in range(f-self.window,f+self.window+1) for i in self.lookup.get(t,())
               if not self.matches[i] and self.notes[i][1]==j]
        if not valid:
            self.out_of_time+=1
            return
        i=min(valid,key=lambda x:abs(self.notes[x][0]-f))
        self.matches[i]=True
        self.hit+=1
        delay=f-self.notes[i][0]
        self.deltas.append(abs(delay)*40)
        if delay>0 and i in self.stalled:
            self.log("补到这一音",f"{KEY_NAMES[j]} 晚 {delay*40} ms，仍在窗口内","ok")
            self.recover.append(i)
        if self.first_miss is not None and self.first_reentry is None and self.notes[i][0]>self.first_miss:
            self.first_reentry=f
            self.gaps.append((f-self.first_miss)*40)
            self.log("按拍重新加入",f"间隔 {self.gaps[-1]} ms","ok")
            self.first_miss=None
            self.last_feedback=f

    def play(self,f):
        self.targeted=[]
        # The decision sees an observed key edge and elapsed score time.
        # Only the actuator layer reads the fault schedule or unlock time.
        for i in list(self.awaiting):
            scheduled,j,length=self.notes[i]
            age=f-scheduled
            if self.awaiting[i] or self.matches[i]:
                self.releases[j]=max(self.releases[j],scheduled+length,f+2)
                if self.mode=="retry" and age>self.window+1:
                    self.late+=1
                    self.log("延迟追弹",f"{KEY_NAMES[j]} 迟到 {(age-1)*40} ms","alert")
                del self.awaiting[i]
                continue
            allowed=10 if self.mode=="retry" else (0 if self.mode=="direct" else self.window)
            if age==1 and self.use_prediction and self.monitor and self.monitor.score is not None:
                if not self.monitor.is_hot:allowed=0
                else:self.log("预测偏差超限","检查缺失的琴键行程","agent")
            if age>allowed:
                self.log("跳过漏音",f"{KEY_NAMES[j]} · 后续音符保持原节拍","system")
                self.releases[j]=0
                del self.awaiting[i]
                continue
            self.releases[j]=f+1
        for i in self.lookup.get(f,()):
            _,j,length=self.notes[i]
            self.targeted.append(j)
            if self.mode=="duet" and j>=5:continue
            self.awaiting[i]=False
            self.releases[j]=f+1
        prev=f-self.window-1
        for i in self.lookup.get(prev,()):
            if self.matches[i]:continue
            self.failed.append(i)
            self.first_miss=prev
            self.first_reentry=None
            self.last_feedback=f
            self.log("错过窗口",KEY_NAMES[self.notes[i][1]]+" 未在 ±80 ms 内按下","alert")
        self.risk=1. if any(self.notes[i][0]<f for i in self.awaiting) else max(0.,self.risk-.074)
        if f<self.start:
            self.step_id=0
            self.headline=f"准备《{self.name}》"
            self.note="对齐手位，等待第一个音"
        elif self.first_miss is not None or self.risk>.85:
            self.step_id=2
            self.headline="检测到琴键延迟"
            self.note="按原曲谱继续" if self.mode=="direct" else "等待阻塞解除再补弹" if self.mode=="retry" else "超过 80 ms 就保留下一个节拍"
        elif f-self.last_feedback<20:
            self.step_id=3
            self.headline="跟回节拍"
            self.note="左手保持伴奏，右手重新加入"
        elif f>=self.duration-self.step*4:
            self.step_id=4
            self.headline="收束和弦"
            self.note="等待按键复位"
        else:
            self.step_id=3 if self.failed else 1
            bar=1+(f-self.start)//(8*self.step)
            self.headline=f"{self.name} · 第 {bar} 小节"
            self.note="你负责右手，跟随橙色音符" if self.mode=="duet" else "按键行程超过阈值后计分"
        self.progress=f/self.duration

    def stats(self):
        past=sum(1 for i,(t,j,n) in enumerate(self.notes) if self.frame>=t+self.window or self.matches[i])
        f1=2.*self.hit/max(1,self.actual+past)
        return dict(tp=self.hit,fp=self.actual-self.hit,fn=max(0,past-self.hit),f1=round(f1,4),
                    timing=round(float(np.mean(self.deltas)),2) if self.deltas else None,
                    reentry=self.gaps[-1] if self.gaps else None,tilt=round(self.worst,2),
                    played=self.actual,total=self.count)

    def update(self):
        f=self.frame+1
        self.events=[]
        self.targeted=[]
        if not self.free:self.play(f)
        manual=np.array([name in self.keys for name in KEYS]) | (self.manual_pulse>=f)
        order=manual if self.free else (self.releases>f)|manual
        self.intended=order.astype(float)
        if not self.free:
            for i in self.lookup.get(f,()):
                if self.mode=="duet" and self.notes[i][1]>=5:continue
                if self.want_jam:
                    self.trigger_fault(i,self.want_jam,f)
                    self.want_jam=0
                elif i in self.faults:self.trigger_fault(i,self.faults[i],f)
        self.last_order=self.intended.copy()
        self.last_order[self.lock_until>f]=0.
        self.player.advance(self.last_order)
        depression=self.player.values[np.asarray(FINGERS)-21]
        new=np.where(self.active,depression>.018,depression>=ACTIVE)
        for j in np.flatnonzero(new!=self.active):
            if new[j]:self.mark(FINGERS[j],f)
            else:self.events.append([FINGERS[j],False])
        self.active=new
        for i in self.awaiting:
            if new[self.notes[i][1]]:self.awaiting[i]=True
        tilt=math.degrees(math.acos(clamp(float(self.d.xmat[1,8]),-1.,1.)))
        self.worst=max(self.worst,tilt)
        self.max_travel=max(self.max_travel,float(np.linalg.norm(self.d.qpos[:2])))
        if self.worst>28. or self.d.qpos[2]<.57:
            self.fall=True
            self.end(False,"站立失稳","躯干离开演奏范围")
        if not self.free and f>=self.duration:
            f1=2.*self.hit/max(1,self.actual+self.count)
            self.end(f1>=.9,"演奏结束",f"命中 {self.hit}/{self.count} 音 · F1 {100*f1:.1f}% · 最大倾角 {self.worst:.1f}°")
        if self.free and f>=9000:self.end(True,"自由演奏完成",f"共弹奏 {self.actual} 音")

    def state(self):
        x=self.stats()
        met=[metric("音符 F1",f"{x['f1']*100:.1f}","%",x["f1"]),metric("平均时差","—" if x["timing"] is None else f"{x['timing']:.1f}","ms"),
             metric("重新加入",x["reentry"] or "—","ms"),metric("最大倾角",f"{self.worst:.1f}","°")]
        if self.free:met=[metric("已弹",self.actual,"音"),metric("同时发声",int(self.active.sum()),"音"),
                          metric("琴键总数",88,"键"),met[-1]]
        return dict(metrics=met,keys=np.flatnonzero(self.active).tolist(),events=self.events,
                    targetKeys=self.targeted,fail=self.failed[-5:],musicStats=x,
                    beat=round((self.frame-self.start)/(2*self.step),4))
