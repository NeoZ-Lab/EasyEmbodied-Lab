"""Verify and join the precommitted LIBERO development runs with masked choices.

The browser receives only selected motion traces, decoded summaries and MP4s.
Full queues, the evidence arrays and unpublished files stay outside HTTP roots.
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import shutil

from paths import DATA, CODE
from paths.legacy import matches_source
from . import decisions
from .dev_vote import STORE, PLAN, MASKS, digest, write

ROOT=DATA/"playground"
OUTPUT=ROOT/"assets"/"development"
PREVIEW=ROOT/"qa"/"dev-preview"
NAMES=("C","H","B","D","P0","P1","P2","P3","swap","reverse","mask","alarm")
PATHS=("C","A","H","B","D_retry","hold","P_retry","P_more")


def read(p):
    return json.loads(p.read_text())


def join(mode,vote):
    if mode=="D":
        return {"close":"hold","handback":"B","retry_grasp":"D_retry"}[vote]
    if mode in MASKS:
        return {"close":"P_more","handback":"hold","retry_grasp":"P_retry"}[vote]
    raise ValueError(mode)


def resolve(summary,choices):
    """One fixed suffix per observation mask. No oracle maximization."""
    paths=summary["paths"]
    out={}
    for name in ("C","H","B"):
        out[name]=dict(path=name if name in paths else "C",fallback=name not in paths)
    for name in MASKS:
        if not summary["available"]:
            fallback="hold" if name!="D" and "hold" in paths else out["B"]["path"]
            out[name]=dict(path=fallback,fallback=True)
            continue
        if name not in choices:continue
        vote=choices[name]
        path=join(name,vote["choice"])
        guarded=path not in paths
        if guarded:path="B" if name=="D" else "hold"
        assert path in paths
        out[name]=dict(**vote,path=path,guarded=guarded,fallback=False)
    if "P3" in out:
        out["alarm"]=dict(path=out["P3"]["path"] if summary.get("alarm")=="R" else "C",
                          fallback=summary.get("alarm")!="R" or out["P3"]["fallback"])
    return out


def outcome(row,name):
    return int(row["paths"][row["selections"][name]["path"]]["success"])


def aggregate(records):
    result={}
    comparison=[r for r in records if r["available"]]
    for name in NAMES:
        available=[r for r in records if name in r["selections"]]
        if len(available)!=len(records):continue
        delta=[outcome(r,name)-outcome(r,"C") for r in available]
        result[name]=dict(ok=sum(outcome(r,name) for r in available),
                          wins=delta.count(1),losses=delta.count(-1),
                          paired=sum(outcome(r,name) for r in comparison),
                          guarded=sum(int(r["selections"][name].get("guarded",False)) for r in comparison),
                          fallback=sum(int(r["selections"][name].get("fallback",False)) for r in available))
    def mixed(row):
        return len({p["success"] for tag,p in row["paths"].items() if tag in ("hold","P_more","P_retry")})>1
    def changed(a,b,ref):
        return sum(1 for r in comparison if a in r["selections"] and b in r["selections"] and
                   r["selections"][a][ref]!=r["selections"][b][ref])
    return dict(n=len(records),first=sum(bool(r["first"]) for r in records),
                aa=sum(r["aa"] is True for r in records),alarm=sum(r.get("alarm")=="R" for r in records),
                primary=sum(bool(r.get("selected")) for r in records),
                compared=len(comparison),coverage=dict(Counter(r["coverage"] for r in records)),
                mixed=sum(int(mixed(r)) for r in comparison),tasks=sorted({r["task"] for r in comparison}),
                paths=sum(len(r["paths"])+int(r.get("aa") is True) for r in records),
                votes=sum(len(r["choices"]) for r in records),
                retry_before=sum(int(r["guard"]["retry_before"]) for r in comparison),
                retry_after=sum(int(r["guard"]["retry_after"]) for r in comparison),
                changes={a+"_"+b:{key:changed(a,b,key) for key in ("choice","path")} for a,b in
                         [("P0","P1"),("P1","P2"),("P2","P3"),("P3","swap"),("P3","reverse"),("P0","mask")]},
                modes=result)


def prepare(summary, folder, target, votes):
    case=summary["case"]
    key=case["key"]
    dest=target/key
    dest.mkdir(exist_ok=True)
    meta=summary["paths"]
    if summary["first"] is not None:
        assert summary["aa"] and meta["A"]["trace"]==meta["C"]["trace"]
        assert digest(folder/"A.json")==meta["C"]["trace"]
    assert set(meta)<=set(PATHS)
    paths={}
    traces={}
    for tag,info in meta.items():
        if tag=="A":continue
        video=folder/(tag+".mp4")
        trace=folder/(tag+".json")
        assert digest(video)==info["video"] and digest(trace)==info["trace"]
        data=read(trace)
        assert len(data)==info["steps"]+1 and data[-1]["ok"]==info["success"] and 0<info["steps"]<=220
        assert all(r["t"]==i for i,r in enumerate(data))
        assert sum(r["phase"] in ("regrip","close","retry_grasp") for r in data)<=40
        traces[tag]=data
        compact=[dict(step=r["t"],stage=r["phase"],action=r["action"],command=r["command"],
                      gap=r["gap"],xyz_mm=[round(v*1000,2) for v in r["state"][:3]],signature=r["sig"],
                      key=r["key"],success=r["ok"]) for r in data]
        write(dest/(tag+".json"),dict(rows=compact))
        source=dest/(tag+".mp4")
        if not source.is_file() or digest(source)!=info["video"]:
            temp=dest/(tag+".part")
            shutil.copyfile(video,temp)
            if digest(temp)!=info["video"]:raise IOError("media verification failed")
            temp.replace(source)
        paths[tag]=dict(**info,compact=digest(dest/(tag+".json")))
    anchors=[]
    for field,sha_key,allowed in [("first","first_sha",list(traces)),
            ("second","second_sha",["B","D_retry","hold","P_retry","P_more"]),
            ("probe","after_sha",["hold","P_retry","P_more"])]:
        frame=summary.get(field)
        if frame is None:continue
        common=[n for n in allowed if n in traces]
        if not common:raise ValueError("missing anchor")
        prefix=[r["sig"] for r in traces[common[0]][:frame+1]]
        assert len(prefix)==frame+1 and len(set(prefix))==frame+1
        for variant in common[1:]:assert prefix==[r["sig"] for r in traces[variant][:frame+1]]
        anchors.append(dict(frame=frame,kind=field,digest=summary[sha_key],signature=prefix[-1],tracks=common))
    keep=("first","second","probe","first_alarm","alarm","aa","selected","available","coverage","flags",
          "signals","e5","guard","issued_stage","candidate","prefix","readout_calls","wall","evidence")
    item={k:summary[k] for k in keep if k in summary}
    item.update(key=key,task=case["task"],seed=case["init"],condition=case["condition"],
             onset=case["onset"],duration=case["duration"],initial=case["init_sha256"],
             trial=summary["trial"],paths=paths,anchors=anchors,choices=votes,
             selections=resolve(summary,votes))
    if item["available"]:item["cues"]=decisions.build(dest,item,traces["hold"])
    return item


def load_group(store,plan_path,target,preview,expected):
    protocol=read(store/"protocol.json")
    assert protocol["plan"]==digest(plan_path)
    plan=read(plan_path)
    assert len(plan["cases"])==expected and plan["horizon"]==220 and plan["noise"]==42
    if expected==60:
        assert plan["pilot"]==digest(PLAN)
        assert matches_source(CODE/"playground/development_more.py",plan["wrapper"])
        assert matches_source(CODE/"playground/dev_vote.py",plan["policy"])
    source=protocol["source"]
    assert matches_source(CODE/"playground/development.py",source)
    records=[]
    loaded=None
    if (store/"choices.json").exists():
        loaded=read(store/"choices.json")
        assert matches_source(CODE/"playground/dev_vote.py",loaded["source"]["policy"])
        assert loaded["source"]["plan"]==digest(plan_path)
        assert loaded["source"]["head"]==digest(CODE/"inference/rua.py")
    for case in plan["cases"]:
        key=case["key"]
        folder=store/key
        if not (folder/"summary.json").is_file():
            if preview:continue
            raise RuntimeError("not finished")
        summary=read(folder/"summary.json")
        assert summary["source"]==source and summary["case"]==case and not (folder/"invalid.json").exists()
        votes={}
        if summary["available"] and loaded is not None:
            assert digest(folder/"evidence.npz")==loaded["source"]["evidence"][key]==summary["evidence"]
            for name in MASKS:
                choice=loaded["choices"].get(key+"/"+name)
                if choice:votes[name]=choice
                elif not preview and not (name=="swap" and loaded["source"]["pairs"][key] is None):
                    raise RuntimeError("missing selection "+key+"/"+name)
        if not preview and summary["available"] and "P3" not in votes:raise RuntimeError("unscored row")
        records.append(prepare(summary,folder,target,votes))
    if not preview and len(records)!=expected:raise ValueError("missing cases")
    return records,dict(plan=protocol["plan"],source=source,rules=protocol["rules"],
                        voting=loaded["source"] if loaded else None)


def coverage(rows):
    allowed={(t,i,k) for t in (3,5,8) for i in range(42,50) for k in ("clean","slip_short","slip_long")}
    keys={r["key"] for r in rows}
    actual={(r["task"],r["seed"],r["condition"]) for r in rows}
    assert len(keys)==len(actual)==len(rows) and actual<=allowed
    assert keys<={f"d{i:02d}" for i in range(1,73)}
    if len(rows)==72:
        assert actual==allowed
        for t,i,_ in allowed:
            group=[r for r in rows if (r["task"],r["seed"])==(t,i)]
            assert len({r["initial"] for r in group})==1
            assert len({r["onset"] for r in group})==1


def publish(preview=False,full=False):
    target=PREVIEW if preview else OUTPUT
    target.mkdir(exist_ok=True,parents=True)
    records,details=load_group(STORE,PLAN,target,preview,12)
    if not records:raise RuntimeError("empty report")
    groups=dict(pilot=aggregate(records))
    if full:
        extra=ROOT/"study/dev60"
        more,stamp=load_group(extra,extra/"dev-plan.json",target,preview,60)
        assert stamp["source"]==details["source"] and stamp["rules"]==details["rules"]
        details["extension"]=stamp
        if more:groups["extra"]=aggregate(more)
        records+=more
    elif not preview and (target/"index.json").is_file() and read(target/"index.json")["counts"]["n"]>12:
        raise ValueError("refusing to replace the combined report, use --full")
    coverage(records)
    stats=aggregate(records)
    groups.update({str(t):aggregate([r for r in records if r["task"]==t])
                   for t in (3,5,8) if any(r["task"]==t for r in records)})
    groups.update({k:aggregate([r for r in records if r["condition"]==k])
                   for k in ("clean","slip_short","slip_long") if any(r["condition"]==k for r in records)})
    report=dict(schema=2,preview=preview,**details,report=digest(__file__),clips=digest(decisions.__file__),
                cases=records,counts=stats,groups=groups)
    write(target/"index.json",report)
    print(target,len(records),stats["compared"],stats["votes"])


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--preview",action="store_true")
    p.add_argument("--full",action="store_true")
    args=p.parse_args()
    publish(args.preview,args.full)
