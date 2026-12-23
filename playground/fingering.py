"""Plan two hands on the original G1 body. Never change the requested score to fit the player."""
from __future__ import annotations
from bisect import bisect_right
import math
import numpy as np

from .key_reach import aim,span,HOME

SPLIT=63
LIMITS=((-5,4),(-5,5))
GROUPS=tuple(tuple((j,black) for black in (False,True) for j in range(lo,hi+1)) for lo,hi in LIMITS)
FIRST=32
MAX_FRAME=1660
MAX_EVENTS=220
SETTLE=3


def travel(side,before,after):
    if before==after:return 0
    delta=aim(side,before)-aim(side,after)
    return int(10+math.ceil(27*np.linalg.norm(delta[:3])))


def score_input(data):
    """The server accepts a bounded list of MIDI onsets. No raw files, patches or scripts."""
    if not isinstance(data,dict) or set(data)!={"ticks","step"} or type(data["step"]) is not int:
        raise ValueError("invalid score")
    tick=data["ticks"]
    step=data["step"]
    if not 3<=step<=24 or not isinstance(tick,list) or not 1<=len(tick)<=MAX_EVENTS:
        raise ValueError("score outside playable length")
    notes=[]
    for row in tick:
        if not isinstance(row,list) or len(row)!=3 or not all(type(k) is int for k in row):
            raise ValueError("expected onsets, pitches, durations")
        t,key,length=row
        if not 0<=t<=MAX_FRAME or not 21<=key<=108 or not 1<=length<=110:
            raise ValueError("invalid note")
        notes.append((t+FIRST,key,length))
    if len(set((t,k) for t,k,_ in notes))<len(notes):raise ValueError("duplicate onset")
    return "导入的乐谱",step,sorted(notes)


def piece(task,data=None):
    if task=="midi":return score_input(data)
    score=[]
    def add(frame,pitches,duration):
        for pitch in pitches:score.append((FIRST+frame,pitch,duration))
    if task=="spectrum":
        # Four octaves in one pass, groups of white notes followed by the sharps.
        def passages(side,order):
            t=0
            played=set()
            for black in (False,True):
                for offset in order:
                    group=span(side,(offset,black))
                    keys=[k for k in group if k is not None and k not in played]
                    if not keys:continue
                    for k in keys:
                        add(t,[k],5)
                        played.add(k)
                        t+=8
                    t+=24
        passages(0,[-5,0,4])
        passages(1,[5,0,-5])
        assert sorted(x[1] for x in score)==list(range(40,89))
        return "四个八度",8,sorted(score)
    if task=="crossfade":
        # Original call-and-answer parts with separate hand entries and moving harmonies.
        left=((48,55),(43,50),(41,48),(47,53),(49,56),(46,51),(45,52),(48,55))
        right=((76,79,74,72),(79,81,83,86),(86,84,83,81),(74,72,69,67),
               (66,68,70,73),(73,75,78,80),(81,83,86,84),(79,74,76,72))
        step=8
        for i,(chord,high) in enumerate(zip(left,right)):
            t=i*step*8
            add(t,chord,19)
            add(t+step*3,[chord[-1]],11)
            for j,pitch in enumerate(high):add(t+step*(1+j),[pitch],step-2)
        return "折光",step,sorted(score)
    if task=="nocturne":
        # An original slow piece with separated dyads and broken chords on the black keys.
        left=((45,52),(49,54),(48,55),(52,59),(54,61),(45,52),(42,49),(48,55))
        right=((72,76,79),(73,78,80),(79,83,86),(69,72,74),(68,70,73),(67,69,74),(66,70,73),(72,76,79))
        step=10
        for i,(chord,high) in enumerate(zip(left,right)):
            t=i*step*8
            add(t,chord,26)
            add(t+step,[high[1]],7)
            add(t+step*2,[high[0],high[-1]],14)
            add(t+step*4,[high[1]],8)
        return "夜航",step,sorted(score)
    raise ValueError("unknown piece")


def itinerary(notes,side):
    """Maximum number of assignable onsets, then less motion.

    A node covers all available notes in one chord for one hand position. Edges
    require the previous key release, a finite transfer duration and settling.
    Histories hold the best path ending in a given position up to each tick.
    """
    events={}
    for i,(t,n,d) in enumerate(notes):
        if (n>SPLIT)==bool(side):events.setdefault(t,[]).append(i)
    poses=GROUPS[side]
    covers={g:span(side,g) for g in poses}
    costs={(g,n):travel(side,g,n) for g in poses for n in poses}
    histories={g:[[],[]] for g in poses}
    for t,ids in sorted(events.items()):
        for group in poses:
            picks=tuple(i for i in ids if notes[i][1] in covers[group])
            if not picks:continue
            # Each value is (onsets assigned, negative movement cost, previous path).
            initial=costs[HOME,group]
            best=(0,-initial,())
            for g,(times,items) in histories.items():
                cost=costs[g,group]
                limit=t-(cost+SETTLE+5 if cost else 1)
                j=bisect_right(times,limit)-1
                if j<0:continue
                val=items[j]
                candidate=(val[0],val[1]-cost,val[2])
                if candidate[:2]>best[:2]:best=candidate
            entry=best[0]+len(picks),best[1],best[2]+((t,group,picks),)
            times,items=histories[group]
            if not items or entry[:2]>items[-1][:2]:
                times.append(t)
                items.append(entry)
    return max((items[-1] for _,items in histories.values() if items),key=lambda p:p[:2],default=(0,0,()))[2]


def compile_score(notes):
    allocated={}
    actions=[]
    raw=[]
    for side in (0,1):
        chain=itinerary(notes,side)
        prev=HOME
        for t,g,picks in chain:
            shift=travel(side,prev,g)
            if shift:
                start=t-SETTLE-shift
                assert start>0
                actions.append((start,side,g))
            for i in picks:
                pitch=notes[i][1]
                finger=span(side,g).index(pitch)+side*5
                allocated[i]=finger
            prev=g
    actions.sort()
    next_shift=[(side,t) for t,side,_ in actions]
    next_press={}
    for i in reversed(range(len(notes))):
        t,p,d=notes[i]
        j=allocated.get(i,-1)
        if j>=0:
            nearest=min([next_press.get(j,10000),*(at for s,at in next_shift if j//5==s and at>t)])
            d=max(1,min(d,nearest-t-2))
            next_press[j]=t
        raw.append((t,j,d))
    return list(reversed(raw)),actions
