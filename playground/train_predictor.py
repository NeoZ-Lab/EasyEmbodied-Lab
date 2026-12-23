"""Small action-conditioned joint embedding predictors. No task labels enter the loss.

This program runs outside the web app using the project's inference environment.
"""
from __future__ import annotations
import argparse
import copy
import json
import math
import os
import time

import numpy as np
import torch
from torch import nn
from torch.nn import functional as fn

from .spec import FAMILIES, FEATURE_VERSION, HORIZON, OUT, STREAMS

BATCH=768
LATENT=32
WIDTH=96
DECAY=.984


def make_rows(scene):
    """Index by episode, including held-out complete trajectories. No random frame split."""
    horizon=HORIZON[scene]
    parts={key:[] for key in ("train","valid","test")}
    rejected=[]
    for k in range(1000,1116):
        part="train" if k<1080 else "valid" if k<1096 else "test"
        with np.load(STREAMS/scene/f"{k}.npz",allow_pickle=False) as d:
            if not bool(d["eligible"]):
                rejected.append(k)
                continue
            x,u=d["x"],d["u"]
        n=len(u)
        indexes=np.arange(2,n-horizon+1)
        # Past and present observations. u[t] is the just-issued setpoint.
        xx=np.stack((x[indexes-2],x[indexes-1],x[indexes],x[indexes+horizon]),axis=1)
        parts[part].append((xx,u[indexes]))
    data={k:tuple(np.concatenate(y) for y in zip(*v)) for k,v in parts.items()}
    tx,tu=data["train"]
    weights={}
    for name,a in (("x",tx[:,2]),("u",tu)):
        w=weights[name+"_mean"]=np.mean(a,axis=0,dtype=np.float64).astype(np.float32)
        std=weights[name+"_std"]=np.maximum(.00015,a.std(0,dtype=np.float64)).astype(np.float32)
        if not np.isfinite(w).all() or not np.isfinite(std).all():raise ValueError("invalid training inputs")
    for name,(obs,cmd) in data.items():
        x=np.clip((obs-weights["x_mean"])/weights["x_std"],-7.,7.)
        u=np.clip((cmd-weights["u_mean"])/weights["u_std"],-7.,7.)
        data[name]=(x,u)
    return data,weights,dict(episodes={k:len(v) for k,v in parts.items()},
                             windows={k:len(x) for k,(x,u) in data.items()},excluded=rejected)


def block(dim,out,size):
    return nn.Sequential(nn.Linear(dim,size),nn.SiLU(),nn.Linear(size,out))


class Agent(nn.Module):
    def __init__(self,nx,nu):
        super().__init__()
        self.online=block(nx,LATENT,WIDTH)
        self.target=copy.deepcopy(self.online).requires_grad_(False)
        self.pred=block(3*LATENT+nu,LATENT,192)
        self.reconstruct=block(LATENT,nx,WIDTH)

    def forward(self,x,u):
        z=self.online(x[:,:3])
        with torch.no_grad():goal=self.target(x[:,3])
        b=z[:,2]
        context=torch.cat((b,b-z[:,1],z[:,1]-z[:,0],u),dim=-1)
        forecast=b+self.pred(context)
        return b,forecast,goal

    @torch.no_grad()
    def ema(self):
        for a,b in zip(self.target.parameters(),self.online.parameters()):
            a.lerp_(b,1.-DECAY)


def measure(model,xy):
    # Move the consolidated error vectors back to the host only once per evaluation.
    model.eval()
    x,u=xy
    with torch.no_grad():
        z,y,t=model(x,u)
        _,bad,_=model(x,torch.roll(u,len(x)//3,0))
        errors=torch.stack([((v-t)**2).mean(-1).sqrt() for v in (y,z,bad)],dim=1)
        s=t.std(dim=0).mean()
        e=errors.cpu().numpy()
    return dict(rmse=float(e[:,0].mean()),persist=float(e[:,1].mean()),permuted=float(e[:,2].mean()),
                q95=float(np.quantile(e[:,0],.95)),q995=float(np.quantile(e[:,0],.995)),z_std=float(s))


def train(scene,args):
    start=time.monotonic()
    seed=22000+FAMILIES.index(scene)
    torch.manual_seed(seed)
    data,payload,metadata=make_rows(scene)
    mode=args.device
    tensors={k:(torch.from_numpy(v).to(mode),torch.from_numpy(u).to(mode)) for k,(v,u) in data.items()}
    xx,uu=tensors["train"]
    model=Agent(xx.shape[-1],uu.shape[-1]).to(mode)
    optimizer=torch.optim.AdamW([p for p in model.parameters() if p.requires_grad],lr=.0022,weight_decay=.001,
                                fused=mode=="cuda")
    ramp=torch.optim.lr_scheduler.CosineAnnealingLR(optimizer,args.epochs,eta_min=.00012)
    best=None
    for epoch in range(1,args.epochs+1):
        model.train()
        permutation=torch.randperm(len(xx),device=mode)
        for lo in range(0,len(xx),BATCH):
            batch=permutation[lo:lo+BATCH]
            if len(batch)<32:continue
            x,u=xx[batch],uu[batch]
            optimizer.zero_grad(set_to_none=True)
            z,y,t=model(x,u)
            cov=(z-z.mean(0)).T@(z-z.mean(0))/(len(z)-1)
            diag=torch.diagonal(cov)
            # Variance, decorrelation and a small current-state reconstruction term
            # discourage a constant representation and keep contact signals observable.
            loss=fn.smooth_l1_loss(y,t,beta=.21)+.15*fn.relu(.85-(diag+.0001).sqrt()).mean()
            loss=loss+.006*(cov.square().sum()-diag.square().sum())/LATENT
            loss=loss+.145*fn.smooth_l1_loss(model.reconstruct(z),x[:,2],beta=.4)
            loss.backward()
            torch.nn.utils.clip_grad_norm_([p for p in model.parameters() if p.requires_grad],3.)
            optimizer.step()
            model.ema()
        ramp.step()
        if epoch%10==0 or epoch==args.epochs:
            valid=measure(model,tensors["valid"])
            # Only validation episodes are used to choose the checkpoint.
            score=valid["rmse"]/max(.00001,valid["persist"])
            if best is None or score<best[0]:
                best=(score,epoch,copy.deepcopy(model.state_dict()),valid)
            if epoch%30==0 or epoch==args.epochs:
                print(scene,epoch,"holdout / persistence",round(score,4),"spread",round(valid["z_std"],3),flush=True)
    rate,ep,state,valid=best
    model.load_state_dict(state)
    performance=measure(model,tensors["test"])
    if not np.isfinite(list(performance.values())).all() or performance["z_std"]<.1:
        raise ValueError("collapsed or nonfinite representation")
    for k,v in state.items():
        if not k.startswith("reconstruct."):payload[k]=v.detach().cpu().numpy()
    vx,vu=tensors["test"]
    pick=np.linspace(0,len(vx)-1,60,dtype=int)
    with torch.no_grad():
        z,y,t=model(vx[pick],vu[pick])
        payload.update(check_x=vx[pick].cpu().numpy(),check_u=vu[pick].cpu().numpy(),
                       check_y=y.cpu().numpy(),check_target=t.cpu().numpy())
    metadata.update(scene=scene,version=FEATURE_VERSION,device=mode,torch=torch.__version__,train_seed=seed,
                    calibration=valid,holdout=performance,best_epoch=ep,epochs=args.epochs,
                    threshold=max(.001,valid["q995"]),horizon=HORIZON[scene],ema=DECAY,
                    wall_s=round(time.monotonic()-start,2))
    if mode=="cuda":metadata.update(peak_mb=int(torch.cuda.max_memory_allocated()/1024**2))
    np.savez(OUT/(scene+".npz"),**payload,metadata=np.asarray(json.dumps(metadata)))
    print(scene,"RESULT",ep,performance,metadata["wall_s"],flush=True)
    return metadata


def main():
    arg=argparse.ArgumentParser()
    arg.add_argument("--epochs",type=int,default=90)
    arg.add_argument("--device",choices=("cpu","cuda"),default="cpu")
    arg.add_argument("--scenes",nargs="+",choices=FAMILIES,default=list(FAMILIES))
    args=arg.parse_args()
    torch.set_num_threads(1 if args.device=="cuda" else 3)
    if args.device=="cuda":
        torch.cuda.set_per_process_memory_fraction(.04,0)
        print("single device",torch.cuda.get_device_name(),flush=True)
    OUT.mkdir(exist_ok=True,parents=True)
    result={}
    for k in args.scenes:
        result[k]=train(k,args)
    if set(args.scenes)==set(FAMILIES):(OUT/"manifest.json").write_text(json.dumps(result,indent=2))


if __name__=="__main__":main()
