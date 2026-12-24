"""Publish the passive detector experiment, with all abstentions retained."""
import argparse
from pathlib import Path
from shutil import copyfile

from paths import CODE
from paths.legacy import matches_source
from .late_policy import measure, TOOLS, PROTOCOL
from .dev_report import digest, read, write, ROOT, PREVIEW, OUTPUT

STORE=ROOT/"study"/"delayed"
ORDERS=("normal","reverse")
VOTE={"inspect":"inspect","handback":"C","retry_grasp":"back"}
MODES=("C",*TOOLS,*ORDERS,"consensus")


def select(paths,votes):
    if not set(paths)-{"C"}:
        return {k:dict(path="C",fallback=k!="C") for k in MODES}
    selected={k:dict(path=k if k in paths else "C",fallback=k not in paths) for k in ("C",*TOOLS)}
    for name,meta in votes.items():
        assert name in ORDERS
        track=VOTE[meta["choice"]]
        assert track in paths
        selected[name]=dict(**meta,path=track,fallback=False)
    if all(k in votes for k in ORDERS):
        agree=selected["normal"]["path"]==selected["reverse"]["path"]
        selected["consensus"]=dict(path=selected["normal"]["path"] if agree else "C",fallback=not agree)
    return selected


def summarize(rows):
    out={}
    for mode in MODES:
        if any(mode not in r["outcomes"] for r in rows):continue
        diffs=[int(r["outcomes"][mode])-int(r["outcomes"]["C"]) for r in rows]
        out[mode]=dict(ok=sum(r["outcomes"][mode] for r in rows),wins=diffs.count(1),losses=diffs.count(-1),
                       active=sum(r["tracks"][mode]!="C" for r in rows),
                       paired=sum(r["outcomes"][mode] for r in rows if r["check"]["trigger"]))
    return dict(n=len(rows),compared=sum(r["check"]["trigger"] for r in rows),
                signal=sum(r["check"]["loss"] is not None for r in rows),
                tested=sum(r["check"]["at"] is not None for r in rows),
                disagreements=sum(r["diverged"] is True for r in rows),votes=sum(r["votes"] for r in rows),
                modes=out)


def check_file(src,dest,fingerprint):
    assert digest(src)==fingerprint
    if not dest.is_file() or digest(dest)!=fingerprint:
        tmp=dest.with_suffix(".part")
        copyfile(src,tmp)
        if digest(tmp)!=fingerprint:raise IOError("video copy verification failed")
        tmp.replace(dest)


def export(record,late,center,rows,folder,output):
    key="l"+record["key"][1:]
    t=late["check"]["at"]
    assert t==late["check"]["loss"]+PROTOCOL["check"] and late["reads"]==4
    assert late["signature"]==rows[t]["sig"] and len(late["digest"])==64
    target=output/key
    target.mkdir(exist_ok=True)
    paths={"C":record["paths"]["C"]}
    for ext,k in [("json","compact"),("mp4","video")]:
        check_file(output/record["key"]/("C."+ext),target/("C."+ext),paths["C"][k])
    assert set(late["paths"])<={*TOOLS,"A"}
    assert set(late["paths"])>={"redraw"}
    for name,info in late["paths"].items():
        trace=folder/(name+".json")
        assert digest(trace)==info["trace"]
        data=read(trace)
        assert len(data)==info["steps"]+1 and data[-1]["ok"]==info["success"] and t<info["steps"]<=220
        assert [r["t"] for r in data]==list(range(len(data)))
        assert data[:t+1]==rows[:t+1]
        if name=="A":
            assert info["trace"]==late["paths"]["redraw"]["trace"]
            continue
        compact=[dict(step=r["t"],stage=r["phase"],action=r["action"],command=r["command"],
                      gap=r["gap"],xyz_mm=[round(v*1000,2) for v in r["state"][:3]],
                      signature=r["sig"],key=r["key"],success=r["ok"]) for r in data]
        write(target/(name+".json"),dict(rows=compact))
        check_file(folder/(name+".mp4"),target/(name+".mp4"),info["video"])
        paths[name]=dict(**info,compact=digest(target/(name+".json")))
    record_meta={k:record[k] for k in ("task","seed","condition","onset","duration","initial")}
    anchor=dict(kind="late",frame=t,digest=late["digest"],signature=late["signature"],tracks=list(paths))
    return dict(key=key,source=record["key"],**record_meta,paths=paths,anchors=[anchor],
                check=late["check"],available=False,first=t,aa="A" in late["paths"],
                e5=late["e5"],reads=late["reads"],evidence=late["evidence"],choices=center,
                selections=select(paths,center))


def publish(preview):
    output=PREVIEW if preview else OUTPUT
    protocol=read(STORE/"schedule.json")
    schedule=digest(STORE/"schedule.json")
    assert protocol["protocol"]==PROTOCOL and len(protocol["cases"])==72
    folders = {"rua.py": "inference", "control.py": "libero_lab"}
    for name, checksum in protocol["sources"].items():
        assert matches_source(CODE / folders.get(name, "playground") / name, checksum), name
    master=read(output/"index.json")
    known={r["key"]:r for r in master["cases"]}
    assert preview or len(known)==72
    ledger=[]
    videos=[]
    ballot=read(STORE/"votes.json") if (STORE/"votes.json").exists() else None
    if ballot:assert ballot["source"]["plan"]==schedule
    for i,row in enumerate(protocol["cases"],1):
        key=row["key"]
        assert key=="d%02d"%i
        folder=STORE/key
        if preview and (key not in known or not (folder/"summary.json").is_file()):continue
        record=known[key]
        late=read(folder/"summary.json")
        assert late["episode"]==row and late["protocol"]==schedule
        assert row["init_sha256"]==record["initial"] and row["condition"]==record["condition"]
        path=ROOT/"study"/("dev12" if i<=12 else "dev60")/key/"C.json"
        assert digest(path)==late["input"]==record["paths"]["C"]["trace"]
        rows=read(path)
        check=measure(rows)
        assert check==late["check"]
        tracks={"C":record["paths"]["C"]}
        votes={}
        lkey=diverged=None
        if check["trigger"]:
            assert digest(folder/"evidence.npz")==late["evidence"]
            if ballot:
                assert ballot["source"]["evidence"][key]==late["evidence"]
                votes={d:ballot["choices"][key+"/"+d] for d in ORDERS if key+"/"+d in ballot["choices"]}
            if len(votes)!=2 and not preview:raise RuntimeError("missing vote "+key)
            if len(votes)==2:diverged=votes["normal"]["choice"]!=votes["reverse"]["choice"]
            video=export(record,late,votes,rows,folder,output)
            videos.append(video)
            lkey=video["key"]
            tracks=video["paths"]
        selected=select(tracks,votes)
        execution={name:a["path"] for name,a in selected.items()}
        ledger.append(dict(source=key,key=lkey,task=row["task"],seed=row["init"],condition=row["condition"],
                           check=check,tracks=execution,diverged=diverged,votes=len(votes),
                           outcomes={k:bool(tracks[v]["success"]) for k,v in execution.items()}))
    assert videos and (preview or len(ledger)==72)
    stats=summarize(ledger)
    if not preview:assert stats["votes"]==len(ballot["choices"])==2*len(videos)
    groups={k:summarize([r for r in ledger if r["condition"]==k]) for k in ("clean","slip_short","slip_long")}
    write(output/"late.json",dict(schema=1,preview=preview,late=True,plan=protocol["protocol"],sources=protocol["sources"],
          schedule=schedule,report=digest(Path(__file__)),base=digest(output/"index.json"),scope=protocol["scope"],
          cases=videos,ledger=ledger,counts=stats,groups=groups))
    print(output,stats)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--preview",action="store_true")
    publish(p.parse_args().preview)
