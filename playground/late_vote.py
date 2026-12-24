"""Ask Fast-RUA twice per triggered late check, on evidence-only inputs."""
import argparse
import json
from pathlib import Path
import numpy as np

from paths import DATA,CODE
from inference.client import Models
from libero_lab.control import reversed_options,rounded,select_tool,tool_options
from .dev_vote import digest,write,fingerprint

STORE=DATA/"playground/study/delayed"


def inputs(sample,reverse=False):
    s=sample["state"]
    issued=sample["history"]
    assert np.all(issued[:,6]<0)
    candidates=tool_options(s,float(issued[-1,6]),np.zeros(3),40,None,())
    choices=[]
    for v in candidates:
        if v["tool"] not in ("inspect","retry_grasp","handback"):continue
        choices.append(dict(v,letter=chr(65+len(choices))))
    assert choices[-1]["tool"]=="handback"
    choices[-1]["description"]="continue the untouched main policy without additional recovery actions"
    if reverse:choices=reversed_options(choices)
    obs={k:sample[k] for k in ("state","front","wrist")}
    t=int(sample["t"])
    history=[dict(t=t-5,state=rounded(sample["old"]),command=rounded(issued))]
    evidence=dict(action_conditioned_5step_latent_rmse=round(float(sample["e5"]),6),
                  prior="finger gap enlarged during a commanded grasp, then let the main policy work for 30 steps",
                  ten_recent_commands="open",gap_mm=round(float(abs(s[6]-s[7])*1000.),3))
    return (choices,obs,str(sample["instruction"]),history,"开爪移动",evidence,40,1,None)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--gpu",default="auto")
    args=p.parse_args()
    filename=STORE/"schedule.json"
    plan=json.loads(filename.read_text())
    assert plan["sources"]["late_vote.py"]==digest(__file__)
    assert plan["sources"]["rua.py"]==digest(CODE/"inference/rua.py")
    samples={}
    for r in plan["cases"]:
        key=r["key"]
        if not (STORE/key/"summary.json").is_file():raise RuntimeError("incomplete "+key)
        evidence=STORE/key/"evidence.npz"
        if evidence.exists():samples[key]=evidence
    source=dict(plan=digest(filename),evidence={k:digest(v) for k,v in samples.items()})
    dest=STORE/"votes.json"
    log=json.loads(dest.read_text()) if dest.is_file() else dict(source=source,choices={})
    if log["source"]!=source:raise RuntimeError("input has changed")
    pending=[(k,d) for k in samples for d in ("normal","reverse") if k+"/"+d not in log["choices"]]
    write(dest,log)
    with Models(["rua"] if pending else [],args.gpu) as models:
        for k,d in pending:
            with np.load(samples[k],allow_pickle=False) as sample:packet=inputs(sample,d=="reverse")
            choice,trace=select_tool(models["rua"],*packet)
            scores={x["tool"]:float(trace["scores"][x["letter"]]) for x in packet[0]}
            log["choices"][k+"/"+d]=dict(choice=choice["tool"],digest=fingerprint(packet),
                                    scores=scores,ms=trace["total_ms"])
            write(dest,log)
            print("VOTE",k,d,choice["tool"],flush=True)
    print("COMPLETE",len(samples),len(log["choices"]),flush=True)


if __name__=="__main__":main()
