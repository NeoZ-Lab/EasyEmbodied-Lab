"""Convert just the locomotion actor and its observation statistics to CPU NumPy."""
from paths import DATA
import numpy as np
import torch

def export():
    folder=DATA/"playground/deps/go2_atomic/go2_atomic_skills/assets/extracted"
    weights=torch.load(folder/"walker_actor.pt",map_location="cpu",weights_only=True)
    net=torch.nn.Sequential(torch.nn.Linear(47,512),torch.nn.Tanh(),
           torch.nn.Linear(512,256),torch.nn.Tanh(),torch.nn.Linear(256,128),torch.nn.Tanh(),torch.nn.Linear(128,12))
    net.load_state_dict(weights)
    with np.load(folder/"walker_norm.npz",allow_pickle=False) as n:
        p={k:n[k].astype(np.float32) for k in ("mean","var","epsilon","clip")}
    p.update({k:v.detach().numpy() for k,v in weights.items()})
    x=torch.from_numpy(np.random.default_rng(413).normal(size=(48,47)).astype(np.float32))
    z=(x-torch.as_tensor(p["mean"]))/torch.sqrt(torch.as_tensor(p["var"])+float(p["epsilon"]))
    with torch.no_grad():
        y=net(z.clamp(-float(p["clip"]),float(p["clip"]))).clamp(-1,1)*3.
    np.savez(DATA/"playground/policies/go2.npz",**p,x=x.numpy(),y=y.numpy())
    print("exported",len(weights),"tensors")

if __name__=="__main__":export()
