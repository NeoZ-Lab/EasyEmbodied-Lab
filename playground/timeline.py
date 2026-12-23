"""Deterministic in-memory branch points. Control messages apply before the next frame."""
from __future__ import annotations
import copy
from collections import deque

import mujoco as mj
import numpy as np

FULL=mj.mjtState.mjSTATE_INTEGRATION
TICK=25
LIMIT=80


def clone_logic(world):
    memo={id(world.m):world.m}
    if world.d is not None:memo[id(world.d)]=None
    if hasattr(world,"robot") and world.robot.scratch is not None:
        memo[id(world.robot.scratch)]=None
    if world.scene=="go2":
        net=world.walker.net
        memo[id(net)]=net
    if hasattr(world,"monitor") and hasattr(world.monitor,"weights"):
        memo[id(world.monitor.weights)]=world.monitor.weights
    return copy.deepcopy(world,memo)


class Snapshot:
    """MuJoCo integration state plus the previous force estimate used for the next PD command."""
    def __init__(self,world):
        self.f=world.frame
        m=world.m
        self.state=np.empty(mj.mj_stateSize(m,FULL))
        mj.mj_getState(m,world.d,self.state,FULL)
        self.bias=world.d.qfrc_bias.copy()
        self.logic=clone_logic(world)

    def restore(self):
        world=clone_logic(self.logic)
        m=world.m
        d=world.d=mj.MjData(m)
        for attr in ("robot","walker","player"):
            if hasattr(world,attr):getattr(world,attr).d=d
        if hasattr(world,"robot"):world.robot.scratch=mj.MjData(m)
        mj.mj_setState(m,d,self.state,FULL)
        mj.mj_fwdPosition(m,d)
        d.qfrc_bias[:]=self.bias
        return world


class Timeline:
    def __init__(self,world):
        self.world=world
        self.stamps=deque([Snapshot(world)],maxlen=LIMIT)
        self.commands=deque()
        self.revisions=0

    @property
    def earliest(self):return self.stamps[0].f

    def advance(self):
        w=self.world
        if w.terminal:return
        w.advance()
        if w.frame%TICK==0:
            self.stamps.append(Snapshot(w))
            while self.commands and self.commands[0][0]<self.earliest:self.commands.popleft()

    @staticmethod
    def dispatch(world,name,value):
        if name=="_answer":
            from .practice import apply_answer
            apply_answer(world,value)
        else:
            world.control(name,value)

    def control(self,name,value=None):
        if self.world.terminal:return
        if name=="keys" and self.world.keys==set(value):return
        self.dispatch(self.world,name,value)
        self.commands.append((self.world.frame,name,value))

    def rewind(self,frame):
        if type(frame) is not int or not self.earliest<=frame<self.world.frame:
            raise ValueError("invalid branch point")
        while self.stamps[-1].f>frame:self.stamps.pop()
        world=self.stamps[-1].restore()
        while self.commands and self.commands[-1][0]>=frame:self.commands.pop()
        for t,name,value in self.commands:
            if t<world.frame:continue
            while world.frame<t:world.advance()
            self.dispatch(world,name,value)
        while world.frame<frame:world.advance()
        self.revisions+=1
        self.world=world
        self.control("keys",[])
        world.log("回到此刻",f"第 {self.revisions} 条新分支 · {world.clock:.2f} s","system")
        return world
