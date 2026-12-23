"""Local Fast-RUA logits at the G1 pre-lift decision. Sensor-only inputs.

This worker has no imports from MuJoCo or access to the branch outcome table.
Batching groups exact token lengths so no padding or terminal offsets are needed.
"""
from __future__ import annotations
import argparse
import base64
import itertools
from io import BytesIO
from pathlib import Path
import json
import sys
import time
import numpy as np
from PIL import Image

from paths import DATA
from .plans import frozen
from .finger_policy import CHOICES,VERSION,STORE,fingerprint,digest,write

ORDERS={"normal":CHOICES,"reverse":CHOICES[::-1]}
for seq in itertools.permutations(CHOICES):
    if seq not in ORDERS.values():ORDERS["order"+str(len(ORDERS))]=seq
SYSTEM="""You supervise an upright G1 in the protect_progress household task.
It must move an orange cup to a mat, close the door, then leave without dropping it.
You have just commanded a parallel gripper to close. No lift has happened yet.
Two calibrated segmented overhead views show the same region, before and after that command.
Orange is the cup. Blue rectangles are finger pads. Up in the image is farther into the cabinet.
When properly centered, the pads flank the orange cup at the same height in the image.
Reason about whether extra squeezing at this location could actually capture the cup.
A nominal grip spans 68 mm. Empty closed jaws reach 44 mm, fully open jaws span 114 mm.
Choose the least costly permitted action likely to complete the task. Return one letter only."""
DESCRIPTIONS={"lift":"Lift now and carry to the mat. No extra time.",
              "hold":"Maintain closing pressure HERE for 0.72 seconds before lifting; a jam may clear.",
              "align":"Open, withdraw, remeasure the cup position and grasp again; costs 3.64 seconds."}


def verify(e):
    if set(e)!={"schema","views","gap","offset","ratio","history"} or e["schema"]!=VERSION:
        raise ValueError("invalid fields")
    if len(e["views"])!=2 or any(len(v)>10000 for v in e["views"]):raise ValueError("invalid views")
    if not 0<=e["gap"]<=180 or not 0<=e["ratio"]<1.e5:raise ValueError("unexpected reading")


def request(proc,e,masked,order):
    verify(e)
    seq=ORDERS[order]
    text=f"Measured current jaw gap: {e['gap']:.1f} mm. "
    if not masked:
        text+=f"Finger JEPA prediction error at the end of closing: {e['ratio']:.3f} times the validation limit. "
        text+="Over 1.0 means unexpected dynamics. A brief stall can have cleared. This is not a failure probability."
    else:text+="No dynamics prediction provided."
    text+="\nAvailable actions:\n"+"\n".join(f"{label}. {DESCRIPTIONS[k]}" for label,k in zip("ABC",seq))
    messages=[dict(role="system",content=SYSTEM),dict(role="user",content=[
        dict(type="text",text="Before squeezing:"),dict(type="image"),
        dict(type="text",text="Now:"),dict(type="image"),
        dict(type="text",text=text+"\nWhich option?")])]
    return proc.apply_chat_template(messages,tokenize=False,add_generation_prompt=True,
               enable_thinking=False)+"I select tool",seq


def decode(v):
    raw=base64.b64decode(v,validate=True)
    with Image.open(BytesIO(raw),formats=["PNG"]) as image:
        if image.size!=(128,128) or image.mode!="RGB":raise ValueError("invalid sensor frame")
        return image.copy()


def infer(net,proc,items):
    import torch
    start=time.monotonic()
    ids=[proc.tokenizer.encode(" "+x,add_special_tokens=False) for x in "ABC"]
    if any(len(i)!=1 for i in ids):raise ValueError("ambiguous tokens")
    images=[decode(v) for _,_,views in items for v in views]
    batch=proc(text=[p for p,_,_ in items],images=images,return_tensors="pt",padding=False).to("cuda")
    size=batch.input_ids.shape[1]
    if size>1200 or len(batch.image_grid_thw)!=2*len(items) or not bool(batch.attention_mask.all()):
        raise ValueError("input layout")
    with torch.inference_mode():
        logits=net(**batch,use_cache=False,logits_to_keep=1).logits[:,-1].float()
        candidates=logits[:,[i[0] for i in ids]]
        scores=candidates.softmax(-1).cpu().tolist()
        mass=(candidates.logsumexp(-1)-logits.logsumexp(-1)).exp().cpu().tolist()
    ms=round(1000*(time.monotonic()-start),2)
    records=[]
    for (prompt,labels,views),s,p in zip(items,scores,mass):
        if not np.isfinite([*s,p]).all():raise ValueError("invalid vote")
        records.append(dict(choice=labels[int(np.argmax(s))],scores=dict(zip(labels,s)),mass=p,
                            tokens=size,batch=len(items),ms_batch=ms,prompt=fingerprint([prompt,views])))
    return records


def launch():
    import torch
    from transformers import AutoProcessor,Qwen3_5ForConditionalGeneration
    if frozen("home")["id"]!="protect_progress":raise ValueError("plan mismatch")
    if not torch.cuda.is_available():return None,"unavailable"
    free,total=torch.cuda.mem_get_info()
    if free<17*1024**3:return None,"busy"
    torch.cuda.set_per_process_memory_fraction(min(1.,16*1024**3/total))
    path=DATA/"models"/"rua"
    proc=AutoProcessor.from_pretrained(path,local_files_only=True,trust_remote_code=False)
    net=Qwen3_5ForConditionalGeneration.from_pretrained(path,local_files_only=True,
        dtype=torch.bfloat16,device_map={"":0},use_safetensors=True,
        attn_implementation="sdpa").eval().requires_grad_(False)
    return net,proc


def live(e):
    import torch
    verify(e)
    net,proc=launch()
    if net is None:return {"status":proc}
    a,b=[infer(net,proc,[(*request(proc,e,False,order),e["views"])])[0] for order in ("normal","reverse")]
    x,y=a["choice"],b["choice"]
    return dict(normal=x,reverse=y,status="ok",digest=fingerprint(e),tool=x if x==y else "fallback",
                peak_mib=round(torch.cuda.max_memory_allocated()/2**20),runs=[a,b])


def main(batch_size):
    import torch
    source=STORE/"blind.json"
    observations=json.loads(source.read_text())
    net,proc=launch()
    if net is None:raise RuntimeError(proc)
    mapping={}
    queue={}
    for code,e in observations.items():
        if code!=fingerprint(e):raise ValueError("evidence fingerprint mismatch")
        keys={}
        for masked in (True,False):
            mode="without" if masked else "with"
            keys[mode]={}
            for order in ORDERS:
                if masked and order not in ("normal","reverse"):continue
                text,labels=request(proc,e,masked,order)
                k=fingerprint([text,e["views"]])
                queue[k]=(text,labels,e["views"])
                keys[mode][order]=k
        mapping[code]=keys
    seed=6519
    info=dict(schema=VERSION,model="Fast-RUA-4B-SFT",n=sum(p.numel() for p in net.parameters()),
              plan=frozen("home")["id"],gpu=torch.cuda.get_device_name(0),device="cuda",
              generator=digest(Path(__file__)),evidence=digest(source),shuffle_seed=seed,orders=ORDERS)
    path=STORE/"logits.json"
    previous=json.loads(path.read_text()) if path.exists() else {}
    if previous and (previous["info"]["generator"]!=info["generator"] or previous["mapping"]!=mapping):
        raise ValueError("stale ballot file")
    results=previous.get("results",{})
    group={}
    codes=sorted(queue)
    np.random.default_rng(seed).shuffle(codes)
    for code in codes:
        if code in results:continue
        size=len(proc.tokenizer.encode(queue[code][0],add_special_tokens=False))
        group.setdefault(size,[]).append(code)
    started=time.monotonic()
    print(info,"records",len(observations),"prompts",len(queue),"pending",len(queue)-len(results),flush=True)
    loops=0
    for group_keys in group.values():
        for start in range(0,len(group_keys),batch_size):
            subset=group_keys[start:start+batch_size]
            try:out=infer(net,proc,[queue[k] for k in subset])
            except torch.cuda.OutOfMemoryError:
                torch.cuda.empty_cache()
                out=[infer(net,proc,[queue[k]])[0] for k in subset]
            for k,r in zip(subset,out):
                assert r["prompt"]==k
                results[k]=r
            loops+=1
            info.update(last_run_s=round(time.monotonic()-started,2),max_mib=round(torch.cuda.max_memory_allocated()/2**20))
            write(path,dict(info=info,mapping=mapping,results=results))
            print("batch",loops,"calls",len(results),"/",len(queue),info["last_run_s"],info["max_mib"],flush=True)
    if set(queue)!=set(results):raise RuntimeError("incomplete")
    print("complete",len(results),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--live",action="store_true")
    p.add_argument("--batch",type=int,choices=range(1,17),default=8)
    args=p.parse_args()
    if args.live:
        try:result=live(json.loads(sys.stdin.buffer.read(24000)))
        except Exception as err:result=dict(status="failed",cause=type(err).__name__)
        print(json.dumps(result,allow_nan=False),flush=True)
    else:main(args.batch)
