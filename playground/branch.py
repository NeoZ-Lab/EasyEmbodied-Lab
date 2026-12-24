"""Fork archived LIBERO trials after the RUA recovery and finish with frozen pi0.5-JEPA.

Run with the original simulator env. All artifacts stay under the playground root.
No target geometry or disturbance labels are provided to any selector.
"""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
from types import SimpleNamespace

os.environ["EMBODIED_RENDERER"]="cpu"
os.environ["EMBODIED_FAST_PREVIEW"]="0"
from libero_lab.sim import Simulation
import numpy as np
from paths import DATA, EPISODES
from libero_lab.snapshot import Snapshot, fingerprint
from libero_lab.control import execute_tool, select_tool, tool_options, rounded
from libero_lab.experiment import signature, get_predictor
from libero_lab.policy import Controller
from inference.client import Models

DEST = DATA/"playground"/"demos"/"fork"
CFG = SimpleNamespace(task=5,policy="pi05-jepa",monitor="observe",calibration="auto",
                      gate="hybrid",preview=False,fork_on_alarm=False)


def dump(path, data):
    staging=path.with_suffix(".new")
    staging.write_text(json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(",",":")))
    staging.replace(path)


def stamp(obs,sim):
    return signature(obs,fingerprint(sim))


def gap(obs):
    return round(float(abs(obs["state"][6]-obs["state"][7])*1000),4)


def movie(path,images):
    tmp=path.with_suffix(".part.mp4")
    with subprocess.Popen(["ffmpeg","-hide_banner","-nostdin","-loglevel","error","-y",
            "-f","rawvideo","-pix_fmt","rgb24","-s","512x256","-r","20","-i","-",
            "-an","-vcodec","libx264","-threads","2","-crf","16","-preset","veryfast",
            "-pix_fmt","yuv420p","-g","10","-movflags","+faststart",str(tmp)], stdin=subprocess.PIPE) as p:
        for image in images:
            p.stdin.write(image.tobytes())
        p.stdin.close()
        if p.wait(timeout=40):
            raise RuntimeError("video encode failed")
    tmp.replace(path)


def record(obs,sim,images,rows,signals=None):
    signals=signals or {}
    images.append(np.concatenate([obs["front"],obs["wrist"]],axis=1))
    rows.append(dict(step=int(obs["step"]),stage=obs["phase"],gap=gap(obs),
        xyz_mm=[round(float(x)*1000,2) for x in obs["state"][:3]],action=obs["action"],
        signature=stamp(obs,sim),success=bool(obs["success"]),
        **{k:float(signals[k]) for k in ("e5","e31","p90","motion","grip","due") if signals.get(k) is not None}))


def restore_prefix(sim,row):
    folder=EPISODES/row["episode_id"]
    meta=json.loads((folder/"meta.json").read_text())
    trace=[json.loads(s) for s in (folder/"trace.jsonl").read_text().splitlines()]
    assert trace[80].get("handback") and trace[79]["rua_steps"]==20
    assert meta["renderer"]=="cpu" and not meta["fast_preview"]
    obs=sim.reset(int(row["seed"]),scripted=False)
    images,rows=[],[]
    for i,step in enumerate(trace[:81]):
        if i:
            obs=sim.step_external(step["action"],step["phase"])
        record(obs,sim,images,rows,step["signals"])
        if rows[-1]["signature"]!=step["signature"]:
            raise RuntimeError(f"prefix drift {i}")
    return obs,images,rows,trace,meta


def finish(sim,models,predictor,meta,snap,obs,images,rows,tool=None):
    snap.restore()
    images,rows=images[:],rows[:]
    assert stamp(obs,sim)==rows[-1]["signature"]
    if tool:
        for _ in range(tool["steps"]):
            if obs["done"]:break
            obs=sim.step_external(execute_tool(tool,obs["state"]),"RUA · "+tool["tool"])
            record(obs,sim,images,rows)
    # The legacy controller invalidates all policy queues before drawing #4 on handback.
    ctrl=Controller(models,CFG,sim.instruction,meta["trial"],sim.horizon,predictor)
    ctrl.handback=True
    ctrl.monitor.step=obs["step"]-1
    start=obs["step"]
    while not obs["done"]:
        ctrl.advance(obs,None)
        cand=ctrl.candidate(obs)
        command,phase,info=ctrl.dispatch(obs,cand,"C")
        obs=sim.step_external(command,phase)
        record(obs,sim,images,rows)
        signals=ctrl.signals()
        for k in ("e5","e31","p90","motion","grip","due"):
            if signals.get(k) is not None:
                rows[-2][k]=float(signals[k])
    return dict(start=start,success=bool(obs["success"]),steps=int(obs["step"]),rows=rows,
                calls=ctrl.samples,tool=tool["tool"] if tool else "handback"),images


def verify(first,second):
    return [r["signature"] for r in first]==[r["signature"] for r in second]


def run_case(row,models,predictor,aa):
    seed=int(row["seed"])
    folder=DEST/str(seed)
    folder.mkdir(parents=True,exist_ok=True)
    sim=Simulation(seed=seed,task_id=5,size=256)
    try:
        obs,images,rows,trace,meta=restore_prefix(sim,row)
        root=Snapshot(sim)
        base_gap=gap(obs)
        base_state=rounded(obs["state"])
        first,vid=finish(sim,models,predictor,meta,root,obs,images,rows)
        original_match=verify(first["rows"],trace)
        if aa:
            second,_=finish(sim,models,predictor,meta,root,obs,images,rows)
            if not verify(first["rows"],second["rows"]):
                raise RuntimeError("identical snapshot did not yield identical continuations")
        print(seed,"continue",first["success"],"old_match",original_match,"repeat",aa,flush=True)
        movie(folder/"direct.mp4",vid)
        dump(folder/"direct.json",first)
        root.restore()
        hold=dict(tool="close",target=rounded(obs["state"][:3]),grip=1.,steps=5)
        for _ in range(5):
            obs=sim.step_external(execute_tool(hold,obs["state"]),"原地闭爪 · 读取反馈")
            record(obs,sim,images,rows)
        fork=Snapshot(sim)
        assert stamp(obs,sim)==rows[-1]["signature"]
        grip=gap(obs)
        options=tool_options(obs["state"],1.,[0.,0.,0.],15,"regrip",[])
        # Add exactly one bounded extra hold for this experiment.
        wait=dict(tool="close",steps=5,grip=1.,unit="m",coordinate_frame="world",
                  target=rounded(obs["state"][:3]),description="maintain the grip in place for five more steps")
        options.insert(0,wait)
        options=[dict(o,letter=chr(65+i)) for i,o in enumerate(options)]
        legal={o["tool"]:o for o in options}
        signal=dict(finger_gap_mm=grip,prior_gap_mm=base_gap,elapsed_steps=5,
                    last_gripper_request="close",prior_tool="regrip")
        pred,vid=finish(sim,models,predictor,meta,fork,obs,images,rows)
        movie(folder/"hold.mp4",vid)
        dump(folder/"hold.json",pred)
        variants={"direct":first,"hold":pred}
        for name,opt in (("retry","retry_grasp"),("long","close")):
            if opt not in legal:continue
            result,vid=finish(sim,models,predictor,meta,fork,obs,images,rows,legal[opt])
            if not verify(pred["rows"][:86],result["rows"][:86]):
                raise RuntimeError("probe prefix drift")
            movie(folder/(name+".mp4"),vid)
            dump(folder/(name+".json"),result)
            variants[name]=result
        pick,rua=select_tool(models["rua"],options,obs,sim.instruction,
            [dict(t=80,state=base_state,tool=hold)],"合爪搬运",signal,15,1,"regrip")
        branch={"close":"long","retry_grasp":"retry","handback":"hold"}[pick["tool"]]
        summary=dict(seed=seed,old_control=int(row["baseline"]),old_adaptive=int(row["adaptive"]),
              original_match=original_match,repeat_checked=aa,first_hash=root.digest,post_hash=fork.digest,
              gap80=base_gap,gap85=grip,real_rua=branch,rua_ms=rua["total_ms"],
              scores={o["tool"]:float(rua["scores"][o["letter"]]) for o in options},
              variants={key:{k:v for k,v in x.items() if k!="rows"} for key,x in variants.items()})
        dump(folder/"summary.json",summary)
        print("RESULT",seed,branch,{k:(int(v["success"]),v["steps"]) for k,v in variants.items()},flush=True)
    finally:
        sim.close()


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--gpu",default="auto")
    p.add_argument("--seeds",type=int,nargs="+",default=[37,40,32,33,34,35,38,39])
    p.add_argument("--repeat",action="store_true")
    args=p.parse_args()
    with (DATA/"reports/v05-stress/pairs.csv").open() as f:
        rows={int(x["seed"]):x for x in csv.DictReader(f) if x["fault"]=="slip" and x["tools"]=="regrip"}
    todo=[s for s in args.seeds if not (DEST/str(s)/"summary.json").is_file()]
    if todo:
        pred=get_predictor(CFG)
        with Models(["pi05-jepa","teacher","rua"],args.gpu) as models:
            for i,s in enumerate(todo):
                run_case(rows[s],models,pred,args.repeat or i==0)
    summary=[json.loads((DEST/str(s)/"summary.json").read_text()) for s in args.seeds]
    dump(DEST/"index.json",summary)
    print("completed",len(summary),"states",sum(len(s["variants"]) for s in summary),"paths")


if __name__=="__main__":
    main()
