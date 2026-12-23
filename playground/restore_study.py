"""Paired physical suffixes. Each layout shares 932 frames, each fault another 17."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
from statistics import median

from .common import HERE,ASSETS,POLICIES
from .restore import Restore,CASES,CLOSED,LIMIT
from .plans import frozen,FROZEN
from .predict import attach
from .timeline import Snapshot

STRATEGIES=("once","door","always","aim","flash")
SEEDS=range(9700,9740)
DEST=ASSETS/"restore-study.json"


def digest(x):
    return hashlib.sha256(x).hexdigest()


def stamp():
    sources=[HERE/(name+".py") for name in ("restore","restore_study","kitchen","kitchen_rig",
                    "predict","locomotion","common","plans","timeline")]
    sources.extend([FROZEN,POLICIES/"g1.npz"])
    return {p.name:digest(p.read_bytes()) for p in sources}


def run(seed):
    w=attach(Restore(seed))
    hashpath=hashlib.sha256()
    while not w.terminal and w.stage!="check":
        w.advance()
        hashpath.update(w.d.qpos.tobytes())
    if w.frame!=932 or not w.first_drop or not w.first_close or not w.placed() or w.closure<CLOSED:
        raise RuntimeError("unexpected common trajectory "+str(seed))
    base=Snapshot(w)
    rows=[]
    for incident in CASES:
        z=base.restore()
        z.setup_fault(incident)
        while not z.waiting and not z.terminal:z.advance()
        assert z.frame==949 and not z.terminal
        after=Snapshot(z)
        common=dict(seed=seed,case=incident,prefix=hashpath.hexdigest(),point=digest(after.state.tobytes()+after.bias.tobytes()),
            first_drop=z.first_drop,first_close=z.first_close,shove=z.magnitude,push=z.shove,doorpulse=z.pulse,
            read_door=z.latest_check,read_cup=z.cam,before_placed=z.placed(),before_shut=z.closure>=CLOSED,
            before_error=round(z.miss*1000,2),upright=bool(z.d.xmat[z.cup_id,8]>.968))
        for strategy in STRATEGIES:
            x=after.restore()
            x.policy=strategy
            sent=False
            needless=False
            while not x.terminal:
                if x.waiting:
                    sent=x.placed(),x.closure>=CLOSED
                x.advance()
                if sent:
                    a=x.decisions[-1]
                    if (a=="replace" and sent[0]) or (a=="door" and sent[1]):needless=True
                    sent=False
            rows.append(common|dict(policy=strategy,actions=x.decisions,ok=x.terminal=="success",
                frame=x.frame,seconds=round(x.clock,2),fallen=x.fallen,placed=x.placed(),shut=x.closure>=CLOSED,
                error=round(x.miss*1000,2),door=round(x.closure*1000,2),tilt=round(x.max_tilt,2),
                double=x.contacts_after,up=round(x.peak_after*1000,2),delta=x.offset,
                regressed=x.violations,loss=x.door_losses,repeat_cup=x.recups,repeat_door=x.retries,
                declined=x.safety_stop,waste=needless,label=x.headline))
    return rows


def summarize(rows):
    initial,paired={},{}
    unique=set()
    for r in rows:
        k=(r["seed"],r["case"])
        assert (k,r["policy"]) not in unique
        unique.add((k,r["policy"]))
        assert initial.setdefault(k[0],r["prefix"])==r["prefix"]
        assert paired.setdefault(k,r["point"])==r["point"]
        assert r["first_drop"]<r["first_close"]<=932
        assert 949<r["frame"]<=2201
        assert r["repeat_cup"]<=1 and r["repeat_door"]<=1
        assert not r["ok"] or (r["placed"] and r["shut"] and not r["fallen"])
    keys={((seed,case),mode) for seed in initial for case in CASES for mode in STRATEGIES}
    assert unique and unique==keys
    def group(sub):
        med=lambda k:round(float(median(r[k] for r in sub)),2)
        total=lambda k:sum(int(r[k]) for r in sub)
        return dict(n=len(sub),ok=total("ok"),falls=total("fallen"),unneeded=total("waste"),
                placed=total("placed"),shut=total("shut"),declined=total("declined"),
                cup=total("repeat_cup"),door=total("repeat_door"),seconds=med("seconds"),
                mean_seconds=round(sum(r["seconds"] for r in sub)/len(sub),3),
                error=med("error"),contact=sum(r["double"]>0 for r in sub),
                raised=sum(r["up"]>=10 for r in sub),failed=[r["seed"] for r in sub if not r["ok"]])
    return {case:{strategy:group([r for r in rows if r["policy"]==strategy and
                  (case=="all" or r["case"]==case)]) for strategy in STRATEGIES} for case in [*CASES,"all"]}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--workers",type=int,default=8)
    args=parser.parse_args()
    assert frozen("home")["id"]=="protect_progress"
    source=stamp()
    records=[]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for i,rows in enumerate(pool.map(run,SEEDS),1):
            records.extend(rows)
            print(i,len(records),flush=True)
    assert source==stamp()
    counts=summarize(records)
    print(json.dumps(counts["all"],ensure_ascii=False))
    payload=dict(version=1,source=source,counts=counts,rows=records,split=[932,949],cases=CASES,policies=STRATEGIES)
    tmp=DEST.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload,ensure_ascii=False,separators=(",",":"),allow_nan=False))
    tmp.replace(DEST)


if __name__=="__main__":main()
