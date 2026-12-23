"""Offline constrained choice by the local Fast-RUA vision-language checkpoint.

This inference process only reads pre-decision evidence. It never opens the file
of branch outcomes. Each candidate order gets a separate forward pass.
"""
from __future__ import annotations
import base64
import hashlib
import json
import os
import time
from pathlib import Path

import numpy as np
from PIL import Image
import torch
from transformers import AutoProcessor, Qwen3_5ForConditionalGeneration
from paths import DATA
from .cup_policy import ACTIONS, CACHE, STORE, VERSION, key
from .plans import frozen

SYSTEM="""You supervise a Franka Panda arm. Its local planner selected the protect_progress task plan.
Pick one permitted short action before descent. Two old wrist depth-segmentation views are shown in
time order. They are from the last search, before moving over the cup, not a current measurement.
Your goal is to finish carrying the cup and close the sliding door without disturbing previous goals.
An extra measurement has a cost. Prefer to reuse a reliable measurement if the situation is stable.
Avoid grasping empty space if the cup may have shifted. Do not output coordinates or code.
Answer with exactly one option letter."""
DESC={
    "reuse":"Resume the approach using the last measured cup center. No extra measurement.",
    "inspect":"Request one fresh wrist measurement now, adjust aim if needed, then approach."
}
TELEMETRY="""The last 19 normalized action-conditioned prediction errors have a peak of {peak:.3f}.
The calibration limit is 1.0. A large error relative to this limit suggests an unexpected change,
but it is not a failure probability. No current wrist scan has been taken yet."""


def decode(x,n):
    v=np.frombuffer(base64.b64decode(x),np.uint8).reshape(n,n).astype(np.float32)
    q=v.astype(int)
    rgb=np.stack([(q>>5)*255/7,((q>>2)&7)*255/7,(q&3)*85],axis=-1).astype(np.uint8)
    return Image.fromarray(np.repeat(np.repeat(rgb,4,axis=0),4,axis=1))


def text_for(proc,e,mode,reverse):
    choices=ACTIONS[::-1] if reverse else ACTIONS
    task="The arm has just arrived over the old cup location. Gripper open, before descent. "
    task+="Old wrist images are "+str(e["image_ages"])+" control ticks old. "
    task+="History-based approach target (mm): "+str(e["estimated_xyz_mm"])+". "
    if mode=="jepa":task+=TELEMETRY.format(peak=e["peak"])
    else:task+="No dynamics prediction signal is available."
    task+="\nPermitted tools\n"+"\n".join(f"{letter}. {name} — {DESC[name]}" for letter,name in zip("AB",choices))
    chat=[{"role":"system","content":SYSTEM},{"role":"user","content":[
        {"type":"text","text":"First search image:"},{"type":"image"},
        {"type":"text","text":"Last search image:"},{"type":"image"},
        {"type":"text","text":task+"\nChoose exactly one option letter."}]}]
    return proc.apply_chat_template(chat,tokenize=False,add_generation_prompt=True,enable_thinking=False)+"I select tool",choices


@torch.inference_mode()
def infer(net,proc,e,mode,reverse):
    t=time.monotonic()
    prompt,names=text_for(proc,e,mode,reverse)
    ids=[proc.tokenizer.encode(" "+letter,add_special_tokens=False) for letter in "AB"]
    assert all(len(i)==1 for i in ids)
    images=[decode(x,e["wrist_size"]) for x in e["views"]]
    batch=proc(text=[prompt],images=images,return_tensors="pt").to("cuda")
    if len(batch.image_grid_thw)!=2 or batch.input_ids.shape[1]>1536:
        raise RuntimeError("unexpected context")
    logits=net(**batch,use_cache=False,logits_to_keep=1).logits[0,-1].float()
    candidates=logits[[i[0] for i in ids]]
    scores=candidates.softmax(-1).cpu().tolist()
    tool=names[int(np.argmax(scores))]
    amount=float(torch.exp(candidates.logsumexp(0)-logits.logsumexp(0)).item())
    return dict(tool=tool,scores=dict(zip(names,scores)),mass=amount,
                tokens=int(batch.input_ids.shape[1]),ms=round(1000*(time.monotonic()-t),2),
                prompt_sha=hashlib.sha256(prompt.encode()).hexdigest())


def decide(normal,reverse):
    return dict(normal=normal["tool"],reverse=reverse["tool"],
                tool=normal["tool"] if normal["tool"]==reverse["tool"] else "fallback")


def write(p,data):
    tmp=p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data,separators=(",",":"),allow_nan=False))
    tmp.replace(p)


def main():
    if frozen("home")["id"]!="protect_progress":raise RuntimeError("Flash plan mismatch")
    evidence=json.loads((STORE/"evidence.json").read_text())
    for e in evidence:
        assert set(e)=={"schema","views","wrist_size","image_ages","estimated_xyz_mm","scores","peak"}
    assert torch.cuda.is_available()
    free,total=torch.cuda.mem_get_info()
    if free<17*1024**3:raise RuntimeError("choose a GPU with 17 GiB free")
    torch.cuda.set_per_process_memory_fraction(min(1.,16*1024**3/total))
    path=DATA/"models"/"rua"
    proc=AutoProcessor.from_pretrained(path,local_files_only=True,trust_remote_code=False)
    net=Qwen3_5ForConditionalGeneration.from_pretrained(path,local_files_only=True,
            dtype=torch.bfloat16,device_map={"":0},use_safetensors=True,attn_implementation="sdpa").eval().requires_grad_(False)
    info=dict(schema=VERSION,model="Fast-RUA-4B-SFT",plan=frozen("home")["id"],
              parameters=sum(p.numel() for p in net.parameters()),device=torch.cuda.get_device_name(0),
              controller=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    write(STORE/"protocol.json",info)
    # Identical blind inputs across a normal/shift pair are run once.
    queue={}
    for e in evidence:
        for mode in ("blind","jepa"):
            for rev in (False,True):
                prompt,_=text_for(proc,e,mode,rev)
                code=key([prompt,e["views"]])
                queue.setdefault(code,(mode,rev,e))
    order=list(queue)
    np.random.default_rng(13111).shuffle(order)
    results={}
    t=time.monotonic()
    print(info,"calls",len(order),flush=True)
    for i,code in enumerate(order,1):
        mode,rev,e=queue[code]
        results[code]=infer(net,proc,e,mode,rev)
        if i%12==0 or i==len(order):
            print(i,len(order),round(time.monotonic()-t,1),"s",round(torch.cuda.max_memory_allocated()/2**20),"MiB",flush=True)
            write(STORE/"raw.json",results)
    report={}
    for e in evidence:
        out={}
        for mode in ("blind","jepa"):
            pair=[results[key([text_for(proc,e,mode,r)[0],e["views"]])] for r in (False,True)]
            out[mode]=dict(decide(*pair),votes=pair)
        report[key(e)]=out
    info.update(calls=len(order),peak_mib=round(torch.cuda.max_memory_allocated()/2**20),
                total_s=round(time.monotonic()-t,2))
    write(STORE/"decisions.json",dict(**info,proposals=report))
    index={k:{f:v["jepa"][f] for f in ("tool","normal","reverse")} for k,v in report.items()}
    write(CACHE,dict(**info,index=index))
    print("cached",len(index),"decisions",flush=True)

if __name__=="__main__":main()
