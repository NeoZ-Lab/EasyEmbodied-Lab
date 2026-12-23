"""Generate clean demonstration streams for action-conditioned predictive learning."""
from __future__ import annotations
import argparse
import json
import multiprocessing as mp
import os
import time

import numpy as np

from .common import ROOT, DT
from .catalog import create
from .features import observation, command, FAMILIES, FEATURE_VERSION

DEST=ROOT/f"training/state-v{FEATURE_VERSION}"
FIRST=1000


def collect(args):
    k,seed=args
    folder=DEST/k
    folder.mkdir(exist_ok=True,parents=True)
    path=folder/f"{seed}.npz"
    if path.exists():return k,-1,True
    rng=np.random.default_rng(seed)
    flags=dict(mode="auto",challenge="normal")
    limit=700
    if k in ("go2","g1"):
        if seed%4==0:flags.update(mode="manual",challenge="clear");limit=207
        elif seed%5==0:flags["challenge"]="clear"
        elif k=="g1" and seed%8==1:flags["challenge"]="station"
    elif k=="arm":
        if seed%3==0:flags["challenge"]="layout"
    elif k=="piano":
        if seed%8==1:flags.update(challenge="clean")
        else:flags.update(mode="manual",challenge="clean");limit=199
    w=create(k,seed,**flags)
    x=[observation(w)]
    u=[]
    keys=[]
    release=-1
    next_time=11
    while not w.terminal and w.frame<limit:
        if flags["mode"]=="manual":
            if w.frame>=next_time:
                if k=="piano":
                    keys=rng.choice(list("asdfghjkl;"),rng.choice((1,1,1,2,2,3,4)),replace=False).tolist()
                    release=w.frame+int(rng.integers(3,15))
                    next_time=release+int(rng.integers(2,9))
                else:
                    choices=["w","wa","wd","we","wq","s","a","d","q","e",""]
                    keys=list(str(rng.choice(choices)))
                    if w.position[0]<-.48 or w.position[0]>4.77:keys=["w" if w.position[0]<0 else "s"]
                    if abs(w.position[1])>1.27:keys=["e" if w.position[1]>0 else "q"]
                    next_time=w.frame+int(rng.integers(9,32))
                w.control("keys",keys)
            if w.frame==release:w.control("keys",[])
        w.advance()
        u.append(command(w))
        x.append(observation(w))
    ok=(w.terminal=="success" or (flags["mode"]=="manual" and not w.terminal and not getattr(w,"hits",0)))
    assert np.isfinite(x).all() and np.isfinite(u).all()
    tmp=path.with_suffix(".tmp")
    with tmp.open("wb") as f:np.savez_compressed(f,x=np.asarray(x),u=np.asarray(u),dt=DT,eligible=bool(ok))
    tmp.replace(path)
    return k,w.frame,ok


def run():
    arg=argparse.ArgumentParser()
    arg.add_argument("--count",type=int,default=100)
    arg.add_argument("--jobs",type=int,default=7)
    arg.add_argument("--scenes",nargs="+",choices=FAMILIES,default=FAMILIES)
    cfg=arg.parse_args()
    t=time.monotonic()
    for k in cfg.scenes:create(k)
    jobs=[(k,n) for n in range(FIRST,FIRST+cfg.count) for k in cfg.scenes]
    stats={key:[0,0,0] for key in cfg.scenes}
    with mp.get_context("fork").Pool(cfg.jobs) as pool:
        for i,(scene,frames,good) in enumerate(pool.imap_unordered(collect,jobs)):
            counts=stats[scene]
            counts[0]+=1
            counts[1]+=max(0,frames)
            counts[2]+=int(not good)
            if (i+1)%25==0:print(i+1,"/",len(jobs),round(time.monotonic()-t,2),flush=True)
    print("new streams, frames and excluded episodes",stats,flush=True)


if __name__=="__main__":run()
