"""Offline paired-outcome and sequential-budget check. Python 3.9+ standard library only."""
import argparse
import csv
import hashlib
import json
import math
import random
from collections import Counter
from pathlib import Path

OPTIONS=("C","H","B","hold","retry","P3","guard","alarm","post","state","jepa","fusion","fusion2")
LEVELS=("free","0","0+","10","10+","25","25+","50","50+","100","100+")
MASKS=("D","P0","P1","P2","P3","swap","reverse","mask")
LATE=("C","redraw","inspect","back","normal","reverse","consensus")
ALL_TASKS=(3,5,8)
SAMPLES=4096


def verify(condition, why):
    if not condition:
        raise ValueError(why)


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def selection(ballot):
    probs=ballot["scores"]
    verify(abs(sum(probs.values())-1.)<.0001 and all(0.<=p<=1. for p in probs.values()),"invalid model probabilities")
    chosen=max(probs,key=probs.get)
    verify(chosen==ballot["choice"],"candidate score and decision differ")
    return chosen


def early(case):
    """Resolve menu output against the legal physical suffixes, before reading any label."""
    paths=set(case["legal"])
    result={"C":"C","H":"H","B":"B" if case["selected"] else "C"}
    if not case["selected"]:
        verify(not case["votes"],"vote without legal primary")
        result.update({m:"C" for m in MASKS})
    else:
        verify(set(case["votes"])==set(MASKS),"incomplete candidate ablation")
        for name,ballot in case["votes"].items():
            choice=selection(ballot)
            if name=="D":
                tag={"handback":"B","close":"hold","retry_grasp":"D_retry"}[choice]
                result[name]=tag if tag in paths else "B"
            else:
                tag={"handback":"hold","close":"P_more","retry_grasp":"P_retry"}[choice]
                result[name]=tag if tag in paths else "hold"
    result["alarm"]=result["P3"] if case["alarm"]=="R" else "C"
    return result


def delayed(case):
    if not case["late"]["trigger"]:
        return dict.fromkeys(LATE,"C")
    chosen={k:k for k in LATE[:4]}
    for side in ("normal","reverse"):
        action=selection(case["delayed_votes"][side])
        chosen[side]={"handback":"C","inspect":"inspect","retry_grasp":"back"}[action]
    chosen["consensus"]=chosen["normal"] if chosen["normal"]==chosen["reverse"] else "C"
    return chosen


def offer(c,mode):
    # (requested, branch, units billed if accepted, extra model observations).
    if mode=="C":return False,"C",0,0
    if mode=="H":return c["first"] is not None,"H",3,0
    if not c["selected"]:return False,"C",0,0
    if mode in ("B","hold"):return True,mode,0,0
    if mode=="retry":return True,"P_retry" if "P_retry" in c["legal"] else "hold",0,0
    if mode in ("P3","guard","alarm"):
        same=c["votes"]["P3"]["choice"]==c["votes"]["reverse"]["choice"]
        path="hold" if mode=="guard" and not same else c["paths"]["P3"]
        return mode!="alarm" or c["alarm"]=="R",path,2 if mode=="guard" else 1,4
    fold=c["folds"]["fusion" if mode=="post" else mode]
    verify(c["task"] not in fold["sources"],"held-out task leaked")
    return (mode=="post" or fold["take"],fold["post"],2 if mode in ("fusion","fusion2","post") else 0,
            0 if mode=="state" else 4)


def replay(cases,mode,rate,charge_extra=False):
    """Policy and accounting only. Outcomes are joined after the entire pick list is fixed."""
    n=len(cases)
    cap=n*5 if rate is None else n*rate//100
    remaining=n if rate is None else cap
    balance=cap
    picks=[]
    for c in cases:
        want,plan,calls,reads=c["offers"][mode]
        reserve=3 if mode=="H" else 2
        if charge_extra:reserve+=reads
        accept=want and remaining>0 and balance>=reserve
        if accept:
            remaining-=1
            balance-=calls+(reads if charge_extra else 0)
        else:
            plan,calls,reads="C",0,0
        verify(plan in c["legal"] and balance>=0,"invalid branch or budget")
        tools=0
        if plan not in ("C","H"):
            tools=(20 if c["selected"]=="regrip" else 15)+{"B":0,"D_retry":15,"hold":5,"P_retry":20,"P_more":10}[plan]
        verify(tools<=40,"tool budget exceeded")
        picks.append((plan,int(want),int(accept),calls,reads,tools))
    return picks


def evaluate(cases,results,mode,level):
    charge=level.endswith("+")
    rate=None if level=="free" else int(level.rstrip("+"))
    picks=replay(cases,mode,rate,charge)
    rows=[]
    for c,(plan,want,accepted,calls,extra,tools) in zip(cases,picks):
        y=results[c["key"]]
        win=y[plan]
        rows.append(dict(key=c["key"],plan=plan,wanted=want,accepted=accepted,calls=calls,
                         extra=extra,tools=tools,win=win,delta=win-y["C"]))
    return rows


def interval(rows,samples):
    delta=[r["delta"] for r in rows]
    sums=sorted(sum(delta[i] for i in sample) for sample in samples)
    def quantile(q):
        x=(len(sums)-1)*q
        a=math.floor(x)
        b=x-a
        return round(((1-b)*sums[a]+b*sums[a+1])/len(rows)*100,3)
    return [quantile(.025),quantile(.975)]


def load(folder):
    path=Path(folder)
    man=json.loads((path/"manifest.json").read_text(encoding="utf-8"))
    for name,signature in man["sha256"].items():
        verify(Path(name).name==name,"unexpected file name")
        verify(sha((path/name).read_bytes())==signature,"changed file "+name)
    def lines(name):
        return [json.loads(s) for s in (path/name).read_text(encoding="utf-8").splitlines()]
    def table(name):
        with (path/name).open(encoding="utf-8",newline="") as f:
            return list(csv.DictReader(f))
    cases=lines("decisions.jsonl")
    keys=[x["key"] for x in cases]
    verify(keys==["d%02d"%i for i in range(1,73)],"episode order or count")
    expected={(t,i,m) for t in ALL_TASKS for i in range(42,50) for m in ("clean","slip_short","slip_long")}
    verify({(c["task"],c["seed"],c["condition"]) for c in cases}==expected,"unbalanced tasks")
    origins={}
    for c in cases:
        key=c["key"]
        verify(origins.setdefault((c["task"],c["seed"]),c["initial"])==c["initial"],"initial states differ "+key)
        verify(c["aa"] and len(c["prefix"])==64,"missing A/A "+key)
        verify(c["paths"]==early(c) and c["late_paths"]==delayed(c),"decision mismatch "+key)
        verify(set(c["folds"])=={"state","jepa","fusion","fusion2"},"missing folds")
        for fold in c["folds"].values():
            verify(set(fold["sources"])==set(ALL_TASKS)-{c["task"]},"cross-validation "+key)
        c["offers"]={mode:offer(c,mode) for mode in OPTIONS}
    verify(len(set(origins.values()))==24,"unexpected duplicate origin")
    groups={k:{} for k in keys}
    later={k:{} for k in keys}
    by_key={c["key"]:c for c in cases}
    branches=table("branches.csv")
    for r in branches:
        key=r["key"]
        branch=r["branch"]
        c=by_key[key]
        verify(r["clock"]=="sim_steps" and 0<int(r["steps"])<=220,"invalid time")
        verify(r["stage"] in ("early","late") and r["ok"] in ("0","1"),"invalid outcome")
        verify(len(r["trace"])==64 and len(r["prefix"])==64,"missing hash")
        mark="late" if r["stage"]=="late" else "first"
        verify(c["anchors"][mark]["digest"]==r["prefix"] and branch in c["anchors"][mark]["tracks"],"anchor "+key)
        target=(later if mark=="late" else groups)[key]
        verify(branch not in target,"duplicate physical branch")
        target[branch]=int(r["ok"])
    for c in cases:
        key=c["key"]
        verify(set(groups[key])==set(c["legal"]),"missing branch "+key)
        expected={"redraw","inspect","back"} if c["late"]["trigger"] else set()
        verify(set(later[key])==expected,"late branch cover "+key)
        later[key]["C"]=groups[key]["C"]
    samples=[]
    with (path/"resample.csv").open(encoding="ascii") as h:
        for row in csv.reader(h):
            ids=[int(k) for k in row]
            verify(len(ids)==72 and all(0<=i<72 for i in ids),"invalid bootstrap row")
            for start in (0,24,48):
                verify(len({cases[i]["task"] for i in ids[start:start+24]})==1,"split task")
            for start in range(0,72,3):
                block=[cases[i] for i in ids[start:start+3]]
                verify(len({r["seed"] for r in block})==1 and len({r["condition"] for r in block})==3,"split initial")
            samples.append(ids)
    verify(len(samples)==SAMPLES,"bootstrap size")
    return cases,groups,later,table("paired.csv"),samples,lines("fingers.jsonl"),man

def sums(rows,by_key):
    def total(field):
        return sum(r[field] for r in rows)
    return dict(ok=total("win"),gain=sum(r["delta"]>0 for r in rows),harm=sum(r["delta"]<0 for r in rows),
                harm_clean=sum(r["delta"]<0 and by_key[r["key"]]["condition"]=="clean" for r in rows),
                delta=total("delta"),interventions=total("accepted"),requested=total("wanted"),
                calls=total("calls"),reads=total("extra"),steps=total("tools"))


def grip_review(rows):
    verify(len(rows)==60 and {r["index"] for r in rows}==set(range(60)),"finger rows")
    methods={k:dict(ok=0,n=0,ticks=0,falls=0) for k in rows[0]["picked"]}
    origins={}
    for r in rows:
        stem=r["initial"],r["common"]
        verify(origins.setdefault(r["physical"],stem)==stem,"finger initial mismatch")
        verify(len(r["anchor"])==64 and r["frame"]==546,"finger frame")
        g,dx,z=r["gap"],r["offset"],r["ratio"]
        width="align" if g<55 else "hold" if g>83 else "lift"
        error=dx is None or abs(dx)>42
        optical="align" if error else width
        a,b=r["ranked"]["normal"],r["ranked"]["reverse"]
        bad=(a=="lift" and width!="lift") or (a=="hold" and width=="align") or (a!="align" and error)
        action="lift" if z<=1 else optical if bad or a!=b else a
        verify(r["picked"]["flash"]==action and r["picked"]["geometry"]==optical,"finger rule")
        verify(r["picked"]["gap"]==width and r["picked"]["jepa"]==("align" if z>1 else "lift"),"sensor rule")
        verify(set(r["trials"])=={"lift","hold","align"} and set(r["picked"])==set(methods),"finger choices")
        for policy,k in r["picked"].items():
            stat=methods[policy]
            run=r["trials"][k]
            stat["n"]+=1
            stat["ok"]+=int(run["ok"])
            stat["ticks"]+={"lift":0,"hold":18,"align":91}[k]
            stat["falls"]+=int(run["fallen"])
    verify(len(origins)==12,"expected twelve independent worlds")
    for stat in methods.values():
        stat["delay_s"]=round(stat.pop("ticks")*.04/stat["n"],3)
    return methods


def check(folder,quiet=False):
    cases,results,later,published,samples,grips,man=load(folder)
    index={c["key"]:c for c in cases}
    verify(len(published)==len(OPTIONS)*len(LEVELS)*72,"table length")
    trace={(r["mode"],r["level"],r["key"]):r for r in published}
    verify(len(trace)==len(published),"duplicate pick")
    for mode in OPTIONS:
        for level in LEVELS:
            rows=evaluate(cases,results,mode,level)
            for r in rows:
                source=trace[mode,level,r["key"]]
                verify(all(str(v)==source[k] for k,v in r.items()),"ledger mismatch "+str((mode,level,r["key"])))
            summary=sums(rows,index)
            if level=="free":summary["interval"]=interval(rows,samples)
            verify(summary==man["totals"][mode][level],"summary mismatch "+mode+" "+level)
    for label,field,table in (("menu","paths",results),("delayed","late_paths",later)):
        for mode in cases[0][field]:
            pairs=[(table[c["key"]]["C"],table[c["key"]][c[field][mode]]) for c in cases]
            stat=[sum(y for _,y in pairs),pairs.count((0,1)),pairs.count((1,0))]
            verify(stat==man[label][mode],"paired vote "+mode)
    # Same 128 episode orders for every method. Reset each ledger for every draw.
    rng=random.Random(man["seed"])
    counts={name:Counter() for name in OPTIONS}
    for _ in range(128):
        order=rng.sample(cases,len(cases))
        for name in OPTIONS:
            rows=evaluate(order,results,name,"10")
            counts[name][str(sum(r["delta"] for r in rows))]+=1
    verify(counts==man["shuffles"],"permutation mismatch")
    verify(grip_review(grips)==man["grip"],"finger summary mismatch")
    if not quiet:
        print("Verified 72 development episodes, 20 delayed decisions, 60 G1 decisions.")
        print("13 policies x 11 ledgers, 128 shuffles, 4096 grouped samples.")
        print("Free schedule | success / 72 | rescued | harmed | net | clean harms")
        for m in OPTIONS:
            r=man["totals"][m]["free"]
            print(f"{m:12} {r['ok']:>6} {r['gain']:>13} {r['harm']:>8} {r['delta']:>6} {r['harm_clean']:>7}")
    return cases,results,later,grips


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--policy",choices=OPTIONS,default="P3")
    parser.add_argument("--per100",type=int,default=10)
    parser.add_argument("--charge-all",action="store_true")
    parser.add_argument("--shuffle",type=int,help="one optional seed for replay order")
    args=parser.parse_args()
    if not 0<=args.per100<=500:parser.error("use 0 to 500 for --per100")
    cases,results,_,_=check(Path(__file__).resolve().parent)
    if args.shuffle is not None:random.Random(args.shuffle).shuffle(cases)
    level=str(args.per100)+("+" if args.charge_all else "")
    picks=evaluate(cases,results,args.policy,level)
    print("Custom schedule",args.policy,level,sums(picks,{c["key"]:c for c in cases}))
    print("Interventions"," ".join(r["key"]+"="+r["plan"] for r in picks if r["accepted"]) or "none")


if __name__=="__main__":
    main()
