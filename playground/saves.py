"""Opt-in memory snapshots for the interactive CPU rooms.

A bookmark is an unlisted, opaque handle. No model worker, socket, server path,
client-supplied pickle or serialized physics object is ever part of a bookmark.
"""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
import secrets
import time
from .timeline import Snapshot, Timeline

LIFETIME=6*3600
GRACE=20*60


@dataclass(frozen=True)
class Slot:
    snap:Snapshot
    info:dict
    until:float


class Store:
    """Bounded on the ASGI event loop. An explicit save cannot be evicted by automatic ones."""
    def __init__(self,limit=16):
        self.limit=limit
        self.pinned=OrderedDict()
        self.autos=OrderedDict()

    def purge(self,now):
        for shelf in (self.pinned,self.autos):
            while shelf and next(iter(shelf.values())).until<=now:
                shelf.popitem(last=False)

    def save(self,w,info,*,automatic=False,previous=None,now=None):
        if w.terminal:raise ValueError("finished")
        t=time.monotonic() if now is None else now
        self.purge(t)
        shelf=self.autos if automatic else self.pinned
        ttl=GRACE if automatic else LIFETIME
        token=previous if automatic and previous in shelf else secrets.token_urlsafe(24)
        entry=Slot(Snapshot(w),info,t+ttl)
        shelf[token]=entry
        shelf.move_to_end(token)
        while len(shelf)>self.limit:shelf.popitem(last=False)
        return dict(token=token,frame=w.frame,seconds=ttl,auto=automatic)

    def resume(self,token,scene,*,now=None):
        self.purge(time.monotonic() if now is None else now)
        if type(token) is not str or len(token)!=32:return
        entry=self.pinned.get(token) or self.autos.get(token)
        if not entry or scene!=entry.info["id"]:return
        w=entry.snap.restore()
        if w.keys:w.control("keys",[])
        w.log("续玩存档",f"第 {w.frame} 帧 · 按键已松开，回退历史从这里开始","system")
        return Timeline(w),entry.info


store=Store()
