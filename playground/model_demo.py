"""Rebuild the model demonstration from controlled decisions, not from video labels.

The inference process only receives the frozen pre-action observation. Outcome
verification below takes place once each action has been run independently.
"""
from __future__ import annotations

import argparse
import base64
from collections import deque
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
import gzip
from hashlib import sha256
import json
import os

import numpy as np

from . import cup_policy, finger_policy, finger_data
from .common import ASSETS, ROOT
from .features import observation,command
from .finger_collect import check as snap_hash
from .plans import frozen, registry
from .practice import question, apply_answer
from .timeline import Snapshot
from .spec import OUT

FOLDER=ROOT/"showcase"/"models"
EXTRA=ROOT/"policies"/"finger-paired-scores.json"
FEATURED=("shift-1","g1-6","g1-3","shift-447","g1-2","g1-4","normal-1","g1-0")
CHAPTERS={
    "shift-1":("杯位滑动","加入 JEPA 后会改选吗？","no_jepa"),
    "g1-6":("短时卡住","重抓，还是等夹具合上？","jepa"),
    "g1-3":("抓偏了","模型同意，为什么仍要重抓？","raw"),
    "shift-447":("模型误判","两次都同意，也可能选错吗？","jepa"),
    "g1-2":("正常夹持","JEPA 安静时要问模型吗？","raw"),
    "g1-4":("阻塞已解除","同样超限，为什么可以抬手？","jepa"),
    "normal-1":("杯位稳定","旧照片相同时，什么信号不同？","always"),
    "g1-0":("两项同分","并列分数会怎样影响建议？","base"),
}
PROMPTS=ROOT/"policies"/"paired-prompts.json"
WEIGHTS={"home": OUT/"home.npz", "g1": finger_data.NETWORK}
WATCH=("pose","f","t","label","note","tip","ray","result","metrics","kitchen","yaw","gap","contact","mode","checks","strokes")


def read(p):
    return json.loads(p.read_text())


def as_json(obj):
    from .server import wire
    return wire(obj).encode()


def put(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


def evidence_digest(hand,values):
    return finger_policy.fingerprint(values) if hand else cup_policy.key(values)


def make_scores():
    """Export only four scored choices per sensor record from the 460-query experiment."""
    if EXTRA.exists():
        data=read(EXTRA)
        if data["cache"]==finger_policy.digest(finger_policy.CACHE):return data
    raw=read(finger_policy.STORE/"logits.json")
    cache=read(finger_policy.CACHE)
    if raw["info"]!=cache["info"]:raise ValueError("vote metadata mismatch")
    slim={}
    for stamp,mapping in raw["mapping"].items():
        pairs={}
        for mode in ("without","with"):
            pairs[mode]=[raw["results"][mapping[mode][order]] for order in ("normal","reverse")]
            for order,v in zip(("normal","reverse"),pairs[mode]):
                if v["choice"]!=cache["rows"][stamp][mode][order]:raise ValueError("choice mismatch")
        slim[stamp]=pairs
    if set(slim)!=set(cache["rows"]):raise ValueError("incomplete finger capture")
    data=dict(cache=finger_policy.digest(finger_policy.CACHE),source=finger_policy.digest(finger_policy.STORE/"logits.json"),
              generator=raw["info"]["generator"],rows=slim)
    put(EXTRA,as_json(data))
    return data


@lru_cache(maxsize=1)
def bank():
    extra=make_scores()
    result={}
    for row in read(finger_policy.ASSET)["rows"]:
        result["g1-"+str(row["index"])]=(row,extra["rows"][row["code"]])
    for row in read(ASSETS/"cup-choices.json")["records"]:
        pair={mode:row["votes"][name]["votes"] for mode,name in (("with","jepa"),("without","blind"))}
        result[row["scenario"]+"-"+str(row["seed"])]=(row,pair)
    if len(result)!=108:raise ValueError("expected 108 recorded questions")
    return result


def normalized_pair(data,hand):
    """Conserve token order, top ties and prompt digests. These scores are not P(success)."""
    out={}
    ids=finger_policy.CHOICES if hand else cup_policy.ACTIONS
    for kind in ("without","with"):
        rows=[]
        if len(data[kind])!=2:raise ValueError("two orders required")
        for i,r in enumerate(data[kind]):
            order=list(ids[::-1] if i else ids)
            table=r.get("scores",r.get("tools"))
            if set(table)!=set(order) or not all(0<=v<=1 for v in table.values()) or abs(1-sum(table.values()))>1e-4:
                raise ValueError("invalid tool scores")
            best=max(order,key=table.get)
            choice=r.get("choice",r.get("tool",best))
            if choice!=best:raise ValueError("top score mismatch")
            rows.append(dict(choice=choice,scores=table,order=order,
                        ties=[a for a in order if table[a]==table[choice]],
                        tokens=r["tokens"],mass=r["mass"],ms=r.get("ms",r.get("ms_batch")),
                        batch=r.get("batch",1),prompt=r.get("prompt",r.get("prompt_sha"))))
        out[kind]=rows
    return out


def decisions(hand,e,ballots):
    """Neither prediction nor selection receives a seed, branch trajectory or outcome."""
    out={}
    def add(method,action,reason):
        out[method]={"action":action,"reason":reason}
    group={k:dict(normal=v[0]["choice"],reverse=v[1]["choice"]) for k,v in ballots.items()}
    full=group["with"]
    if hand:
        add("base","lift","constant")
        for k in ("jepa","geometry","blind","raw","reverse","flash"):
            act,why=finger_policy.decide(e,k,group)
            add("mixed" if k=="flash" else k,act,why)
        add("always","align","constant")
    else:
        recheck=e["peak"]>1
        act="inspect" if recheck else "reuse"
        add("base","reuse","constant")
        add("jepa",act,"watch" if recheck else "quiet")
        add("blind",group["without"]["normal"],"raw")
        add("raw",full["normal"],"raw")
        add("reverse",full["reverse"],"raw")
        if full["normal"]==full["reverse"]:add("mixed",full["normal"],"agreed")
        else:add("mixed",act,"fallback")
        add("always","inspect","constant")
    # Order-symmetric ablations reuse exactly the same local guards.  Removing
    # JEPA's alert gate is distinct from hiding only the scalar in the prompt.
    blind=group["without"]
    if hand:
        act,why=finger_policy.decide(e,"flash",{"with":blind})
        add("mask",act,why)
        # No prediction signal at all. Ask at every decision and keep the same
        # independent geometry checks (including the disagreement fallback).
        candidate=blind["normal"]
        geom=out["geometry"]["action"]
        if candidate!=blind["reverse"]:add("no_jepa",geom,"disagree")
        elif (candidate=="lift" and geom!="lift") or (candidate=="hold" and geom=="align"):
            add("no_jepa",geom,"veto")
        else:add("no_jepa",candidate,"agreed")
    else:
        same=blind["normal"]==blind["reverse"]
        add("mask",blind["normal"] if same else act,"agreed" if same else "fallback")
        add("no_jepa",blind["normal"] if same else "reuse","agreed" if same else "abstain")
    return out


def describe(key,hand):
    topic,question,compare=CHAPTERS.get(key,("G1 夹杯" if hand else "Panda 取杯","同一观测，换一种决策方式会怎样？","base" if hand else "no_jepa"))
    return dict(id=key,topic=topic,question=question,compare=compare)


def valid_key(key):
    if not isinstance(key,str) or len(key)>13:return False
    name,sep,n=key.partition("-")
    return (sep=="-" and name in ("shift","normal","g1") and n.isascii() and n.isdigit()
            and str(int(n))==n and int(n)<=2999)


def create(key):
    from .server import new_trial
    if not valid_key(key):raise ValueError("unknown test")
    mode,n=key.split("-")
    hand=mode=="g1"
    scene="g1" if hand else "home"
    challenge="kitchen-watch" if hand else mode
    timeline,info=new_trial(dict(scene=scene,challenge=challenge,mode="coach",seed=int(n)))
    return timeline.world,info,hand


def frame(w):
    state=w.packet(log_since=w.serial)
    result={k:state[k] for k in WATCH if k in state}
    if w.scene=="home":
        result["aim"]=w.rescans
        result["probe"]=w.fine_checks
    else:
        result["gap"]=round(float(sum(w.d.qpos[32:34])),5)
    return result


def latent(w,forecast,hand):
    """Read the already issued forecast BEFORE advancing, then encode the observed state."""
    watch=w.monitor
    model=watch.weights
    seen=finger_data.sense(w) if hand else observation(w)
    target=model.net("target",model.norm(seen,"x"))
    err=float(np.sqrt(np.mean((forecast-target)**2)))
    check=watch.window[-1] if hand else watch.score
    if abs(check-err)>1.e-6:raise ValueError("wrong forecast alignment")
    return dict(f=w.frame,issued=w.frame-3,predicted=forecast.tolist(),observed=target.tolist(),
                rmse=err,score=watch.score,threshold=watch.limit,ratio=watch.score/watch.limit if watch.score is not None else None)


@lru_cache(maxsize=1)
def prompt_texts():
    payload=read(PROMPTS)
    if payload["schema"]!=1:raise ValueError("prompts schema")
    return payload["entries"]


def attach_prompts(ballots,hand,evidence):
    for rows in ballots.values():
        for vote in rows:
            text=prompt_texts()[vote["prompt"]]
            digest=(finger_policy.fingerprint([text,evidence["views"]]) if hand
                    else sha256(text.encode()).hexdigest())
            if digest!=vote["prompt"]:raise ValueError("prompt verification failed")
            vote["text"]=text


def coefficients():
    """Export only the learned layers and normalizers, as little-endian float32."""
    result={}
    for key,path in WEIGHTS.items():
        out={}
        with np.load(path,allow_pickle=False) as net:
            for name in net.files:
                if name=="metadata" or name.startswith("check_"):continue
                w=net[name].astype("<f4",copy=False)
                if not np.all(np.isfinite(w)):raise ValueError("non-finite weights")
                out[name]=dict(shape=list(w.shape),data=base64.b64encode(w.tobytes()).decode("ascii"))
        data=gzip.compress(as_json(out),compresslevel=7,mtime=0)
        put(FOLDER/"predictors"/(key+".bin.gz"),data)
        result[key]=dict(sha=sha256(data).hexdigest(),bytes=len(data))
    return result


def inputs(w,hand):
    get=finger_data.sense if hand else observation
    action=finger_data.command if hand else command
    # u is the control applied during the tick ending at f. It can only be
    # paired with x[f-1] or earlier features when issuing the prediction.
    return dict(f=w.frame,x=get(w).tolist(),u=action(w).tolist())


def verify_context(m,samples,rows):
    """Reproduce the forecast from scalar observations, without trusting saved z."""
    packets={r["f"]:r for r in samples}
    encoded={f:m.net("online",m.norm(np.array(r["x"],np.float32),"x")) for f,r in packets.items()}
    for row in rows:
        t=row["issued"]
        ctx=[encoded[f] for f in range(t-2,t+1)]
        u=m.norm(np.array(packets[t+1]["u"],np.float32),"u")
        if np.max(np.abs(m.forecast(ctx,u)-row["predicted"]))>1.e-6:
            raise ValueError("incorrect JEPA feature history")


def check_stop(event):
    if event is not None and event.is_set():raise InterruptedError("closed player")


def prepare(key,event=None):
    w,info,hand=create(key)
    history=deque(maxlen=101)
    latents=deque(maxlen=34)
    samples=deque(maxlen=42 if hand else 39)
    while True:
        check_stop(event)
        if w.frame>= (446 if hand else 0):history.append(frame(w))
        if w.frame>= (505 if hand else 34):samples.append(inputs(w,hand))
        q=question(w)
        if q:break
        if w.terminal or w.frame>600:raise ValueError("question missing")
        issued=w.monitor.pending.get(w.frame+1)
        w.advance()
        if issued is not None:latents.append(latent(w,issued,hand))
    if q["id"]!=("fingers" if hand else "cup"):raise ValueError("unexpected decision")
    e=w.reading if hand else cup_policy.evidence(w)
    verify_context(w.monitor.weights,samples,latents)
    root=Snapshot(w)
    return root,dict(samples=list(samples),info=info,scene="g1" if hand else "home",hand=hand,
          frame=w.frame,evidence=e,digest=evidence_digest(hand,e),start=snap_hash(root),
          prefix=list(history),latent=list(latents),hz=25,**describe(key,hand))


def continuation(snap,action,event=None):
    w=snap.restore()
    if snap_hash(Snapshot(w))!=snap_hash(snap):raise ValueError("branch drift")
    q=question(w)
    apply_answer(w,dict(id=q["id"],choice=action,frame=w.frame))
    tail=[]
    while not w.terminal:
        check_stop(event)
        w.advance()
        if w.frame>1600 or question(w):raise ValueError("unexpected next decision")
        tail.append(frame(w))
    return dict(tail=tail,ok=w.terminal=="success",end=w.frame,seconds=round(w.clock,2),
                note=w.note,headline=w.headline,final=snap_hash(Snapshot(w)))


def replay(key,event=None):
    """Run the fixed action library. No future information reaches the decision policy."""
    root,case=prepare(key,event)
    hand=case["hand"]
    old,raw=bank()[key]
    if case["digest"]!=old["code" if hand else "digest"]:raise ValueError("evidence differs "+key)
    if hand and case["start"]!=old["anchor"]:raise ValueError("physics differs "+key)
    votes=normalized_pair(raw,hand)
    attach_prompts(votes,hand,case["evidence"])
    case.update(ballots=votes,methods=decisions(hand,case["evidence"],votes),source="record")
    chosen=case["methods"]["mixed"]["action"]
    if chosen!=(old["picked"]["flash"] if hand else old["applied"]):raise ValueError("decision differs")
    case["paths"]={}
    for action in (finger_policy.CHOICES if hand else cup_policy.ACTIONS):
        row=continuation(root,action,event)
        ref=old["trials" if hand else "results"][action]
        if row["ok"]!=bool(ref["ok"]) or row["seconds"]!=ref["seconds" if hand else "time"]:
            raise ValueError("outcome mismatch "+key)
        if hand and ref["final"]!=row["final"]:raise ValueError("trajectory mismatch "+key)
        case["paths"][action]=row
    return case


def store_case(key):
    case=replay(key)
    buf=gzip.compress(as_json(case),compresslevel=5,mtime=0)
    put(FOLDER/(key+".bin.gz"),buf)
    return key,len(buf),case["methods"]["mixed"],[(k,r["ok"],r["end"]) for k,r in case["paths"].items()]


def matched(rows,method):
    """Changes and net wins are relative to the user's A, on matched initial conditions."""
    wins=[]
    losses=[]
    changed=[]
    differences=[]
    for row in rows:
        a=row["methods"][method]["action"]
        b=row["methods"]["mixed"]["action"]
        left,right=row["paths"][a],row["paths"][b]
        if a!=b:changed.append(row["id"])
        if right["ok"] and not left["ok"]:wins.append(row["id"])
        if left["ok"] and not right["ok"]:losses.append(row["id"])
        if left["ok"] and right["ok"]:differences.append(left["seconds"]-right["seconds"])
    return dict(n=len(rows),changed=changed,helped=wins,harmed=losses,both=len(differences),
                saved=round(float(np.mean(differences)),3) if differences else None)


def measure():
    """Build a compact index from completed independent paths. No policy sees this index."""
    items={}
    for key in bank():
        buf=(FOLDER/(key+".bin.gz")).read_bytes()
        case=json.loads(gzip.decompress(buf))
        fields=("id","hand","topic","question","compare","frame","start","digest","methods")
        record={k:case[k] for k in fields}
        record["bytes"]=len(buf)
        record["sha"]=sha256(buf).hexdigest()
        record["paths"]={k:{i:v[i] for i in ("ok","end","seconds","headline")} for k,v in case["paths"].items()}
        items[key]=record
    stats={}
    paired={}
    for family in ("g1","shift","normal"):
        selected=[v for k,v in items.items() if k.startswith(family+"-")]
        totals={}
        for name in selected[0]["methods"]:
            count=[v["paths"][v["methods"][name]["action"]] for v in selected]
            totals[name]=dict(n=len(count),ok=sum(x["ok"] for x in count),
                mean=round(float(np.mean([x["seconds"] for x in count if x["ok"]])),2) if any(x["ok"] for x in count) else None)
        stats[family]=totals
        paired[family]={name:matched(selected,name) for name in totals}
    config=dict(schema=1,weights=coefficients(),featured=list(FEATURED),cases=items,stats=stats,paired=paired,
         flash=dict(model=registry()["model"],plan=frozen("home"),runs=[x for x in registry()["runs"] if x["scene"]=="home"]),
         rua=dict(model="Fast-RUA-4B-SFT",device=read(finger_policy.CACHE)["info"]["gpu"],
                  sources={name:finger_policy.digest(path) for name,path in (
                      ("finger",EXTRA),("cup",ASSETS/"cup-choices.json"))}),
         models={scene:finger_policy.digest(path) for scene,path in WEIGHTS.items()})
    put(FOLDER/"index.json",as_json(config))
    return config


def build(workers=5,refresh=False):
    bank()
    wanted=list(dict.fromkeys((*FEATURED,*bank())))
    jobs=[k for k in wanted if refresh or not (FOLDER/(k+".bin.gz")).exists()]
    if jobs:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            for i,record in enumerate(pool.map(store_case,jobs)):
                print(i+1,"/",len(jobs),*record,flush=True)
    ready=measure()
    print(len(ready["cases"]),"verified scenes",sum(len(d["paths"]) for d in ready["cases"].values()),"paths")


def bundle():
    """A small, offline teaching sample. Preserve cohort statistics for all 108 cases."""
    from .portable import encode,render
    config=read(FOLDER/"index.json")
    packed={}
    for key in FEATURED:
        raw=(FOLDER/(key+".bin.gz")).read_bytes()
        entry=config["cases"][key]
        if sha256(raw).hexdigest()!=entry["sha"] or len(raw)!=entry["bytes"]:
            raise ValueError("invalid offline case "+key)
        packed[key]=encode(raw,False)
    for key,meta in config["weights"].items():
        raw=(FOLDER/"predictors"/(key+".bin.gz")).read_bytes()
        if sha256(raw).hexdigest()!=meta["sha"]:raise ValueError("invalid offline model "+key)
        packed[key+"/predictor"]=encode(raw,False)
    config["cases"]={k:config["cases"][k] for k in FEATURED}
    text=render(config,packed,{"home","kitchen"},b"",edition="models").encode()
    target=FOLDER/"EasyEmbodied-Lab.html"
    put(target,text)
    put(target.with_suffix(".sha256"),(sha256(text).hexdigest()+"  "+target.name+"\n").encode())
    print(target,len(text),"bytes",sha256(text).hexdigest())


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--workers",type=int,choices=range(1,13),default=5)
    parser.add_argument("--refresh",action="store_true")
    parser.add_argument("--html",action="store_true",help="only repack the eight verified offline decisions")
    args=parser.parse_args()
    if not args.html or args.refresh:build(args.workers,args.refresh)
    bundle()
