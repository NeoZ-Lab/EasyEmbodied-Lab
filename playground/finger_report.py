"""Join immutable fork outcomes to sensor-only G1 ballots. Does not require a GPU."""
from collections import Counter
from pathlib import Path
import json
from statistics import mean

from .finger_policy import STORE,CHOICES,CACHE,ASSET,VERSION,decide,fingerprint,digest,write
from .finger_collect import stamps,SEEDS,DECISION
from .finger_task import KINDS,profile
from .finger_watch import weights,calibration

METHODS=("lift","hold","align","gap","geometry","jepa","blind","raw","reverse","fusion","six","flash","best")
DELAY={"lift":0.,"hold":.72,"align":3.64}


def compact(batch,results):
    value={}
    for mode in ("without","with"):
        mapping=batch[mode]
        paths={}
        for order,p in mapping.items():
            r=results[p]
            if (r["prompt"]!=p or abs(sum(r["scores"].values())-1)>1.e-4 or set(r["scores"])!=set(CHOICES)
                    or r["choice"]!=max(r["scores"],key=r["scores"].get)):raise ValueError("bad score")
            paths[order]=r
        scores={k:mean(v["scores"][k] for v in paths.values()) for k in CHOICES}
        value[mode]=dict(normal=paths["normal"]["choice"],reverse=paths["reverse"]["choice"],
                         scores=scores,best=max(scores,key=scores.get),
                         orders={k:v["choice"] for k,v in paths.items()})
    return value


def selections(e,vote,records):
    out={}
    for k in METHODS:
        if k=="six":out[k]=vote["with"]["best"]
        elif k=="best":out[k]=min(CHOICES,key=lambda t:(not records[t]["ok"],DELAY[t]))
        else:out[k]=decide(e,k,vote)[0]
    return out


def aggregate(rows):
    n=len(rows)
    counts={}
    for name in METHODS:
        actions=[row["picked"][name] for row in rows]
        trials=[r["trials"][k] for r,k in zip(rows,actions)]
        ok=sum(t["ok"] for t in trials)
        counts[name]=dict(n=n,ok=ok,falls=sum(t["fallen"] for t in trials),
                        success_s=round(mean(t["seconds"] for t in trials if t["ok"]),3) if ok else None,
                        delay_s=round(mean(DELAY[a] for a in actions),3),
                        actions={a:actions.count(a) for a in CHOICES})
    reasons=Counter(r["reason"] for r in rows)
    return dict(n=n,methods=counts,reasons=dict(reasons),alarms=sum(r["evidence"]["ratio"]>1 for r in rows),
                order_changes=sum(r["picked"]["raw"]!=r["picked"]["reverse"] for r in rows),
                jepa_changes=sum(r["picked"]["raw"]!=r["picked"]["blind"] for r in rows),
                any_changes=sum(len(set(r["ranked"].values()))>1 for r in rows))


def verify(report=None,cache=None):
    j=json.loads(ASSET.read_text()) if report is None else report
    v=json.loads(CACHE.read_text()) if cache is None else cache
    assert j["schema"]==v["schema"]==VERSION and stamps()==j["source"]
    assert j["inference"]==digest(Path(__file__).with_name("finger_infer.py"))==v["info"]["generator"]
    assert j["analysis"]==digest(Path(__file__)) and j["calibration"]==calibration()
    assert j["rows"] and j["model"]==weights().meta and {r["index"] for r in j["rows"]}==set(SEEDS)
    assert fingerprint(v)==j["votes"] and {r["code"] for r in j["rows"]}==set(v["rows"])
    assert len(j["rows"])==len(SEEDS) and j["counts"]==aggregate(j["rows"])
    matched={}
    for row in j["rows"]:
        seed,kind=profile(row["index"])
        assert seed==row["physical"] and kind==row["case"]
        proof=row["initial"],row["common"]
        assert matched.setdefault(seed,proof)==proof and row["frame"]==DECISION
        assert row["code"]==fingerprint(row["evidence"])
        ballots=v["rows"][row["code"]]
        assert row["picked"]==selections(row["evidence"],ballots,row["trials"])
        assert row["ranked"]==ballots["with"]["orders"]
        assert row["reason"]==decide(row["evidence"],"flash",ballots)[1]
        assert set(row["trials"])==set(CHOICES)
    assert len(matched)==12
    assert j["groups"]=={k:aggregate([r for r in j["rows"] if r["case"]==k]) for k in KINDS}
    return j


def main():
    before=json.loads((STORE/"blind.json").read_text())
    forks=json.loads((STORE/"forks.json").read_text())
    answers=json.loads((STORE/"logits.json").read_text())
    assert forks["source"]==stamps()
    assert digest(STORE/"blind.json")==forks["evidence"]==answers["info"]["evidence"]
    assert set(answers["mapping"])==set(before)
    paths={p for keys in answers["mapping"].values() for order in keys.values() for p in order.values()}
    assert set(answers["results"])==paths
    result={k:compact(m,answers["results"]) for k,m in answers["mapping"].items()}
    votes=dict(schema=VERSION,info=answers["info"],rows=result)
    rows=forks["rows"]
    for r in rows:
        e=before[r["code"]]
        vote=result[r["code"]]
        assert set(e)=={"schema","views","gap","offset","ratio","history"}
        r.update(evidence=e,picked=selections(e,vote,r["trials"]),ranked=vote["with"]["orders"],
                 reason=decide(e,"flash",vote)[1])
    groups={k:aggregate([r for r in rows if r["case"]==k]) for k in KINDS}
    j=dict(schema=VERSION,source=stamps(),analysis=digest(Path(__file__)),inference=answers["info"]["generator"],
           rows=rows,model=weights().meta,calibration=calibration(),counts=aggregate(rows),
           groups=groups,delay=DELAY,calls=len(paths),votes=fingerprint(votes),physical=12)
    verify(j,votes)
    write(CACHE,votes)
    write(ASSET,j)
    confirm=verify()
    print("records",len(rows),"prompts",len(paths))
    for name,v in confirm["counts"]["methods"].items():print(name,v)
    print({k:v for k,v in j["counts"].items() if k!="methods"})


if __name__=="__main__":main()
