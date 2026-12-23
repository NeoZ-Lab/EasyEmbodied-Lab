"""Healthy G1 finger trajectories. No intervention, task id or outcome in the features."""
from __future__ import annotations
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from pathlib import Path
import argparse
import numpy as np

from paths import DATA

SPOOL=DATA/"playground/study/finger"
NETWORK=DATA/"playground/policies/finger-jepa.npz"
HORIZON=3
PARTS={"train":range(5000,5128),"valid":range(5128,5152),"test":range(5152,5176)}
DECISION=546


def sense(w):
    """Two finger encoders and their velocities. Commands are ordinary position targets."""
    return np.array([*w.d.qpos[32:34],*w.d.qvel[31:33]],dtype=np.float32)


def command(w):
    return np.asarray(w.robot.target[-2:],dtype=np.float32).copy()


def sample(seed):
    from .kitchen import Kitchen
    w=Kitchen(seed,"once","kitchen-closed")
    while w.frame<498 and not w.terminal:w.advance()
    if w.terminal:raise RuntimeError(seed)
    # Independently vary closing speed and commanded width on healthy trials.
    rng=np.random.default_rng(110000+seed)
    ticks=int(rng.integers(10,20))
    gap=rng.uniform(.037,.052)
    for k,(stage,n,p,g,a) in enumerate(w.parts):
        if stage=="grip":w.parts[k]=(stage,ticks,p,gap,a)
        if stage=="raise":w.parts[k]=(stage,n,p,gap,a)
    x=[sense(w)]
    u=[]
    while w.frame<532+ticks+5:
        w.advance()
        if w.terminal:raise RuntimeError(seed)
        x.append(sense(w))
        u.append(command(w))
    return seed,np.stack(x),np.stack(u),ticks


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--workers",type=int,default=7)
    args=ap.parse_args()
    SPOOL.mkdir(parents=True,exist_ok=True)
    src=sha256(Path(__file__).read_bytes()).hexdigest()
    with ProcessPoolExecutor(args.workers) as pool:
        jobs=[seed for seeds in PARTS.values() for seed in seeds]
        for i,(seed,x,u,ticks) in enumerate(pool.map(sample,jobs),1):
            np.savez(SPOOL/f"{seed}.npz",x=x,u=u,duration=ticks,source=src)
            if i%16==0:print(i,"/",len(jobs),flush=True)
    if sha256(Path(__file__).read_bytes()).hexdigest()!=src:raise RuntimeError("source changed")


if __name__=="__main__":main()
