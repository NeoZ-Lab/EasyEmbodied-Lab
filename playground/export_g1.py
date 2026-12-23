"""Extract the upstream G1 LSTM as read-only arrays for small CPU sessions."""
from pathlib import Path
from paths import DATA
import hashlib
import numpy as np
import torch

def main():
    root=DATA/"playground"
    source=root/"deps/unitree_rl_gym/deploy/pre_train/g1/motion.pt"
    model=torch.jit.load(str(source),map_location="cpu").eval()
    weights={k:v.detach().numpy().copy() for k,v in model.state_dict().items()}
    assert not weights['hidden_state'].any() and not weights['cell_state'].any()
    states=np.random.default_rng(117).normal(size=(48,47)).astype("f")
    with torch.inference_mode():
        expected=np.stack([model(torch.tensor(x[None,:])).numpy()[0] for x in states])
    np.savez(root/"policies/g1.npz",**weights,x=states,y=expected,source=hashlib.sha256(source.read_bytes()).hexdigest())
    print(expected.shape)

if __name__=="__main__":main()
