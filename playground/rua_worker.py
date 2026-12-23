"""Single-decision, local-only inference. No simulation, API or branch outcomes here."""
from __future__ import annotations
import json
import sys
import time
from paths import DATA
from .cup_policy import key
from .plans import frozen


def evaluate(e):
    if set(e)!={"schema","views","wrist_size","image_ages","estimated_xyz_mm","scores","peak"}:
        raise ValueError("unexpected fields")
    if len(e["scores"])!=19 or len(e["views"])!=2 or max(e["scores"])!=e["peak"]:
        raise ValueError("unexpected evidence")
    if frozen("home")["id"]!="protect_progress":raise ValueError("plan mismatch")
    import torch
    from .cup_infer import AutoProcessor,Qwen3_5ForConditionalGeneration,infer,decide
    if not torch.cuda.is_available():return {"status":"unavailable"}
    free,total=torch.cuda.mem_get_info()
    if free<17*1024**3:return {"status":"busy"}
    torch.cuda.set_per_process_memory_fraction(min(1,16*1024**3/total))
    path=DATA/"models/rua"
    proc=AutoProcessor.from_pretrained(path,local_files_only=True,trust_remote_code=False)
    net=Qwen3_5ForConditionalGeneration.from_pretrained(path,local_files_only=True,
        dtype=torch.bfloat16,device_map={"":0},use_safetensors=True,
        attn_implementation="sdpa").eval().requires_grad_(False)
    forward,reverse=(infer(net,proc,e,"jepa",reverse) for reverse in (False,True))
    answer=decide(forward,reverse)
    compact=[dict(tools=r["scores"],ms=r["ms"],mass=r["mass"],tokens=r["tokens"]) for r in (forward,reverse)]
    return dict(**answer,status="ok",peak=e["peak"],digest=key(e),runs=compact,
                peak_mib=round(torch.cuda.max_memory_allocated()/2**20))


if __name__=="__main__":
    raw=sys.stdin.buffer.read(20000)
    try:
        value=evaluate(json.loads(raw))
    except Exception as error:
        value={"status":"failed","cause":type(error).__name__}
    print(json.dumps(value,allow_nan=False),flush=True)
