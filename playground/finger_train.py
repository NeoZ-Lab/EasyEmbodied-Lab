"""Train an action-conditioned State-JEPA exclusively on healthy G1 gripper dynamics."""
from __future__ import annotations
import argparse
import copy
from hashlib import sha256
import json
from pathlib import Path
import time
import numpy as np
import torch
from torch.nn import functional as F

from .finger_data import SPOOL,NETWORK,PARTS,HORIZON
from .train_predictor import Agent,LATENT,DECAY,measure


def load():
    result={}
    source=sha256(Path(__file__).with_name("finger_data.py").read_bytes()).hexdigest()
    for split,seeds in PARTS.items():
        rows=[]
        for seed in seeds:
            with np.load(SPOOL/f"{seed}.npz",allow_pickle=False) as f:
                if str(f["source"])!=source:raise RuntimeError("unmatched generator")
                x,u=f["x"],f["u"]
            k=np.arange(2,len(x)-HORIZON)
            rows.append((np.stack([x[k-2],x[k-1],x[k],x[k+HORIZON]],axis=1),u[k]))
        result[split]=tuple(np.concatenate(y) for y in zip(*rows))
    out={}
    for tag,a in zip(("x","u"),(result["train"][0][:,2],result["train"][1])):
        out[tag+"_mean"]=a.mean(0,dtype=np.float64).astype(np.float32)
        out[tag+"_std"]=np.maximum(.00015,a.std(0,dtype=np.float64)).astype(np.float32)
    for split,(x,u) in result.items():
        result[split]=tuple(np.clip((a-out[tag+"_mean"])/out[tag+"_std"],-7,7) for tag,a in (("x",x),("u",u)))
    return result,out


def build(device,epochs):
    started=time.monotonic()
    seed=612221
    torch.manual_seed(seed)
    data,payload=load()
    sets={k:tuple(torch.from_numpy(v).to(device) for v in xy) for k,xy in data.items()}
    xx,uu=sets["train"]
    model=Agent(xx.shape[-1],uu.shape[-1]).to(device)
    opt=torch.optim.AdamW([p for p in model.parameters() if p.requires_grad],lr=.0022,
                          weight_decay=.001,fused=device=="cuda")
    lr=torch.optim.lr_scheduler.CosineAnnealingLR(opt,epochs,eta_min=.00012)
    best=None
    for epoch in range(1,epochs+1):
        model.train()
        for idx in torch.randperm(len(xx),device=device).split(384):
            if len(idx)<32:continue
            x,u=xx[idx],uu[idx]
            opt.zero_grad(set_to_none=True)
            z,y,t=model(x,u)
            center=z-z.mean(0)
            cov=center.T@center/(len(z)-1)
            diag=cov.diagonal()
            loss=F.smooth_l1_loss(y,t,beta=.21)+.15*F.relu(.85-(diag+.0001).sqrt()).mean()
            loss+=.006*(cov.square().sum()-diag.square().sum())/LATENT
            loss+=.145*F.smooth_l1_loss(model.reconstruct(z),x[:,2],beta=.4)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(),3.)
            opt.step()
            model.ema()
        lr.step()
        if epoch%10==0 or epoch==epochs:
            stats=measure(model,sets["valid"])
            relative=stats["rmse"]/max(1.e-6,stats["persist"])
            if best is None or relative<best[0]:best=(relative,epoch,copy.deepcopy(model.state_dict()),stats)
            if epoch%30==0:print(epoch,"validation",round(relative,5),flush=True)
    ratio,ep,weights,calib=best
    model.load_state_dict(weights)
    test=measure(model,sets["test"])
    if test["z_std"]<.1 or not np.isfinite(list(test.values())).all():raise RuntimeError("collapsed model")
    for name,v in weights.items():
        if not name.startswith("reconstruct."):payload[name]=v.cpu().numpy()
    x,u=sets["test"]
    with torch.no_grad():
        sel=np.linspace(0,len(x)-1,68,dtype=int)
        _,y,t=model(x[sel],u[sel])
        payload.update(check_x=x[sel].cpu().numpy(),check_u=u[sel].cpu().numpy(),
                       check_y=y.cpu().numpy(),check_target=t.cpu().numpy())
    meta=dict(scene="g1-fingers",version=1,horizon=HORIZON,train_seed=seed,ema=DECAY,
              samples={k:len(v[0]) for k,v in data.items()},episodes={k:len(v) for k,v in PARTS.items()},
              best_epoch=ep,epochs=epochs,device=device,valid=calib,test=test,
              threshold=max(.001,calib["q995"]),seconds=round(time.monotonic()-started,2),
              source={p.name:sha256(p.read_bytes()).hexdigest() for p in
                      [Path(__file__),Path(__file__).with_name("finger_data.py"),Path(__file__).with_name("train_predictor.py")]})
    if device=="cuda":meta.update(peak_mib=round(torch.cuda.max_memory_allocated()/2**20))
    tmp=NETWORK.with_suffix(".tmp.npz")
    np.savez(tmp,**payload,metadata=np.asarray(json.dumps(meta,allow_nan=False)))
    tmp.replace(NETWORK)
    print(meta)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--device",choices=("cpu","cuda"),default="cpu")
    parser.add_argument("--epochs",type=int,default=150)
    args=parser.parse_args()
    torch.set_num_threads(1)
    if args.device=="cuda":
        free,total=torch.cuda.mem_get_info()
        if free<5*1024**3:raise RuntimeError("GPU busy")
        torch.cuda.set_per_process_memory_fraction(min(1.,1.5*1024**3/total))
    build(args.device,args.epochs)
