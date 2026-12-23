"""Turn ten actual decision snapshots into a self-contained, offline choice player.

One choice per chapter. A prefix is stored once, then every allowed continuation
is integrated independently. The browser never receives or runs a control policy.
"""
from __future__ import annotations

import argparse
from collections import deque
import gzip
import hashlib
import json
from math import isfinite

from .portable import X, KEEP, OUT, encode, render
from .plans import frozen
from .practice import apply_answer, question
from .server import new_trial, wire
from .timeline import Snapshot

WORK=X/"film"/"challenge"
OUTPUT=OUT/"Embodied-challenge.html"
# key, title, scene, disturbance, seed, decision id, initial camera
CASES=(
    ("right","扶起倒杯","g1","kitchen-right",0,"upright","close"),
    ("road","岔路选边","go2","normal",0,"fork","wide"),
    ("drawer","抽屉回弹","arm","jam",0,"stroke","wide"),
    ("switch","差一步","g1","offset",0,"panel","follow"),
    ("handoff","取碗交还","fork","fork",37,"handback","video"),
    ("locate","杯子滑动","home","shift",447,"cup","wide"),
    ("door","保护成果","home","routine",0,"door","wide"),
    ("beat","赶上节拍","piano","normal",0,"late","wide"),
    ("fingers","夹稳了吗","g1","kitchen-watch",0,"fingers","close"),
    ("exit","离场复查","g1","kitchen-restore",0,"exit","close"),
)
BODIES={"g1":"Unitree G1","go2":"Unitree Go2","arm":"Franka Panda","home":"Franka Panda",
        "piano":"G1 · 双手","fork":"LIBERO · 前视与腕部"}
PREFIX={"cup":"inspect","fork":"right"}
REASONS={
    "right":"门已经关好，但把手挡住转腕路径。要同时保住两个目标，可以暂时重新开门，扶杯后再补关。",
    "road":"这一局左侧确实被挡住。等一等也能重新观测，代价是多用一些时间。",
    "drawer":"碰到把手只说明发生了接触。撤手后还要检查实际拉开的行程。",
    "switch":"手没有碰到面板。重复原来的伸手动作无法弥补站位偏差。",
    "handoff":"这一局再闭爪五步后交还最快成功。换初态时，过长的接管也可能把任务做坏。",
    "locate":"杯位在托盘移动后发生变化。可对照复测和沿用旧位置的结果，预测信号也可能误报。",
    "door":"杯子已经摆好。只需补关回弹的柜门，再确认离开时两个目标都成立。",
    "beat":"比较音符 F1 和多敲的次数。过了起音容差还追弹，可能影响下一个音。",
    "fingers":"指间距离大于杯宽，这一局的夹具只是暂时卡住。给它一点时间也能夹稳。",
    "exit":"柜门已经合格，杯子却被碰出了允许范围。应把杯子放回，再核对离场状态。",
}


def frame(w):
    state=w.packet(log_since=w.serial)
    return {k:state[k] for k in KEEP if k in state}


def follow(w,q):
    if q["id"].startswith("note-"):choice="window"
    else:choice=PREFIX.get(q["id"],"repair")
    apply_answer(w,dict(id=q["id"],choice=choice,frame=w.frame))


def generate(case):
    key,title,scene,challenge,seed,target,angle=case
    timeline,info=new_trial(dict(scene=scene,challenge=challenge,mode="coach",seed=seed))
    w=timeline.world
    history=deque(maxlen=101)
    while not w.terminal and w.frame<2200:
        history.append(frame(w))
        q=question(w)
        if q:
            if q["id"]==target or (target=="late" and q["id"].startswith("note-") and w.frame>=200):break
            follow(w,q)
        w.advance()
    else:raise ValueError("missing decision for "+key)
    snap=Snapshot(w)
    paths={}
    for k,label in q["choices"].items():
        sim=snap.restore()
        if frame(sim)["pose"]!=history[-1]["pose"]:raise ValueError("snapshot drift")
        apply_answer(sim,dict(id=q["id"],choice=k,frame=w.frame))
        tail=[]
        while not sim.terminal:
            sim.advance()
            if sim.frame>2200:raise ValueError("unfinished "+key)
            tail.append(frame(sim))
            later=question(sim)
            if later:follow(sim,later)
        text=sim.note if sim.terminal=="success" or key=="right" else sim.headline
        text=text or sim.headline
        if scene=="piano":
            score=sim.stats()
            text=f"音符 F1 {100*score['f1']:.1f}% · 额外 {score['fp']} 音"
        paths[k]=dict(label=label,tail=tail,ok=sim.terminal=="success",end=sim.frame,text=text)
    return dict(info=info,hz=25,q={k:q[k] for k in ("id","frame","title","info")},history=list(history),paths=paths,
                state=hashlib.sha256(snap.state.tobytes()+snap.bias.tobytes()).hexdigest())


def fork():
    folder=X/"demos"/"fork"/"37"
    summary=json.loads((folder/"summary.json").read_text())
    paths={}
    history=None
    for k,label in (("hold","现在交还"),("long","再闭爪 5 步后交还"),("retry","重新抓取后交还")):
        track=json.loads((folder/(k+".json")).read_text())
        rows=track["rows"]
        common=[x["signature"] for x in rows[:86]]
        if history is not None and history!=common:raise ValueError("changed handoff prefix")
        history=common
        if rows[-1]["step"]!=track["steps"]:raise ValueError("invalid endpoint")
        paths[k]=dict(label=label,ok=bool(track["success"]),end=track["steps"],tail=[],
                      text="第 "+str(track["steps"])+" 步"+("完成取碗" if track["success"] else "仍未完成任务"))
    if not summary["repeat_checked"] or rows[85]["gap"]!=summary["gap85"]:raise ValueError("wrong LIBERO snapshot")
    return dict(info=None,hz=20,state=history[-1],history=[],paths=paths,
                q=dict(id="handback",frame=85,title="闭爪五步后，要立即交还吗？",
                       info=f"第 80 步夹指间距 {summary['gap80']:.1f} mm，现在 {summary['gap85']:.1f} mm。目标是取出碗并放到指定位置。"))


def record(case):
    WORK.mkdir(parents=True,exist_ok=True)
    key=case[0]
    payload=fork() if case[2]=="fork" else generate(case)
    if not any(v["ok"] for v in payload["paths"].values()):raise ValueError("no winning choice for "+key)
    print(key,payload["q"],[(k,v["ok"],v["end"],v["text"]) for k,v in payload["paths"].items()],flush=True)
    blob=gzip.compress(wire(payload).encode(),compresslevel=7,mtime=0)
    dest=WORK/(key+".json.gz")
    tmp=dest.with_suffix(".tmp")
    tmp.write_bytes(blob)
    tmp.replace(dest)


def ballot(label, scores, choice, actions):
    """Keep displayed scores separate from outcomes, including the original tie break."""
    if (set(scores)!=set(actions) or choice not in scores
            or any(not isfinite(v) or not 0<=v<=1 for v in scores.values())
            or abs(sum(scores.values())-1)>1e-4 or scores[choice]!=max(scores.values())):
        raise ValueError("invalid recorded tool scores: "+label)
    return dict(label=label,scores=scores,choice=choice,
                ties=[k for k,v in scores.items() if v==scores[choice]])


def model_record(key, card=None):
    """Match recorded Fast-RUA scores to this exact JEPA decision snapshot."""
    folder=X/"showcase"/"models"
    entry=json.loads((folder/"index.json").read_text())["cases"][key]
    raw=(folder/(key+".bin.gz")).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=entry["sha"]:
        raise ValueError("stale model recording "+key)
    case=json.loads(gzip.decompress(raw))
    hand=key=="g1-0"
    actions=("lift","hold","align") if hand else ("reuse","inspect")
    if case["id"]!=key or case["start"]!=entry["start"] or case["source"]!="record":
        raise ValueError("wrong model recording "+key)
    if card is not None:
        if case["start"]!=card["state"] or case["frame"]!=card["q"]["frame"]:
            raise ValueError("different decision snapshot "+key)
        for k in actions:
            if any(case["paths"][k][f]!=card["paths"][k][f] for f in ("ok","end")):
                raise ValueError("different continuation "+key)
    rows=[]
    for kind,normal,reverse in (("without","不带 JEPA · 正序","不带 JEPA · 逆序"),
                                ("with","带 JEPA · 正序","带 JEPA · 逆序")):
        a,b=case["ballots"][kind]
        for label,result in ((normal,a),(reverse,b)):
            rows.append(ballot(label,result["scores"],result["choice"],actions))
    methods={k:case["methods"][k] for k in ("jepa","no_jepa","mixed")}
    if any(m["action"] not in actions for m in methods.values()):
        raise ValueError("illegal model action "+key)
    return dict(id=key,frame=case["frame"],digest=case["digest"],rows=rows,
                methods=methods,actions=actions,ratio=case["evidence"]["ratio" if hand else "peak"])


def handoff_record(card):
    """The original feedback call and the later P2/P3 menu are separate experiments."""
    folder=X/"demos"/"fork"
    summary=json.loads((folder/"37"/"summary.json").read_text())
    measure=json.loads((folder/"measures.json").read_text())["37"]
    if card!=fork() or summary["seed"]!=37 or measure["seed"]!=37:
        raise ValueError("wrong LIBERO handoff")
    tools={"handback":"hold","close":"long","retry_grasp":"retry"}
    actions=list(tools.values())
    def converted(scores):
        return {tools[k]:v for k,v in scores.items()}
    original=ballot("原始反馈",converted(summary["scores"]),summary["real_rua"],actions)
    rows=[]
    for k,label in (("P2","P2 · 不带 JEPA"),("P3","P3 · 带 JEPA"),("reverse","P3 · 逆序")):
        vote=measure["votes"][k]
        path=card["paths"][vote["path"]]
        if (vote["guarded"] or tools[vote["tool"]]!=vote["path"] or
                vote["steps"]!=path["end"] or vote["success"]!=path["ok"]):
            raise ValueError("mismatched handoff "+k)
        rows.append(ballot(label,converted(vote["scores"]),vote["path"],actions))
    return dict(id="fork-37",frame=card["q"]["frame"],digest=card["state"],
                actions=actions,original=original,rows=rows,rmse=measure["e5"],
                plan=frozen("fork")["id"])


def comparison_evidence():
    """Only the two demonstrations with matched recorded votes in the offline reel."""
    return dict(advice=model_record("shift-447"),fork=handoff_record(fork()))


def build():
    packed,menu,meshes={},{},set()
    for key,title,scene,challenge,seed,target,angle in CASES:
        raw=(WORK/(key+".json.gz")).read_bytes()
        data=json.loads(gzip.decompress(raw))
        if data["info"]:
            meshes.add(data["info"].get("geometry") or scene)
        else:
            for k in data["paths"]:
                packed[k+"/video"]=encode((X/"demos"/"fork"/"37"/(k+".mp4")).read_bytes(),False)
        packed[key]=encode(raw,False)
        menu[key]=dict(title=title,scene=scene,body=BODIES[scene],camera=angle,seed=seed,why=REASONS[key])
        if key=="locate":menu[key]["models"]=model_record("shift-447",data)
        if key=="fingers":menu[key]["models"]=model_record("g1-0",data)
        if key=="handoff":menu[key]["models"]=handoff_record(data)
    page=render(menu,packed,meshes,b"",edition="challenge")
    OUT.mkdir(exist_ok=True)
    tmp=OUTPUT.with_suffix(".tmp")
    tmp.write_text(page)
    digest=hashlib.sha256(tmp.read_bytes()).hexdigest()
    tmp.replace(OUTPUT)
    (OUT/"challenge.sha256").write_text(digest+"  "+OUTPUT.name+"\n")
    print(OUTPUT,OUTPUT.stat().st_size,digest)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html",action="store_true",help="reuse existing decision data")
    parser.add_argument("--record",choices=[r[0] for r in CASES]+["all"])
    args=parser.parse_args()
    if not args.html:
        for case in CASES:
            if args.record in (None,"all",case[0]):record(case)
    if not args.record:build()
