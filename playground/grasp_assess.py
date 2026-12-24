"""Offline replay of the causal action tree, with per-call and physical budgets.

No trial from the 168 validation rows is consumed. This is a development
analysis of the first feasible window per episode, not a closed-loop detector.
"""
from __future__ import annotations
import argparse
from collections import defaultdict,Counter
import itertools
from pathlib import Path
import random

import numpy as np

from libero_lab import budget
from . import grasp_policy as rules
from .dev_report import read,write,digest,OUTPUT,PREVIEW,coverage

METHODS=("C","H","B","hold","retry","P3","guard","alarm","post","state","jepa","fusion","fusion2")
BUDGETS=(0,10,25,50,100)
TOOLS={"B":0,"D_retry":15,"hold":5,"P_more":10,"P_retry":20}
SEED=12222026


def gather(folder,items):
    table={}
    ids={}
    for r in items:
        key=r["key"]
        t=r["first"]
        path=folder/key/"C.json"
        if digest(path)!=r["paths"]["C"]["compact"]:raise ValueError("different trace")
        head=read(path)["rows"][:t+1] if t is not None else []
        before=rules.first(head[-6:],r.get("signals",{}),r["selected"])
        ids[key]=tuple(x["signature"] for x in head)
        after=None
        if r["available"]:
            cues=r["cues"]
            after=rules.last(cues["second"]["traces"][-1],cues["probe"]["traces"][-1],r["e5"],
                             r["guard"],r["choices"])
        table[key]=rules.Row(r["task"],r["seed"],before,after,
                             {tag:int(meta["success"]) for tag,meta in r["paths"].items()})
    return table,ids


def request(r,name,pred):
    if name=="C":return False
    if name=="H":return r["first"] is not None
    if not r["selected"]:return False
    if name=="alarm":return r["alarm"]=="R"
    if name in pred:return pred[name]["take"]
    return True


def reserve(name):
    """Upper bound on additional VLA readouts for post-probe predictions, outside RUA accounting."""
    return 4 if name in ("P3","guard","alarm","post","jepa","fusion","fusion2") else 0


def subsequent(r,name,pred):
    if name=="H":return "H",0,0
    if name=="B":return "B",0,0
    if not r["available"]:return ("hold" if "hold" in r["paths"] else "B"),0,0
    reads=reserve(name)
    if reads:assert r["readout_calls"]==reads
    if name=="hold":return "hold",0,0
    if name=="retry":return ("P_retry" if r["guard"]["retry_after"] else "hold"),0,0
    if name in ("P3","alarm"):return r["selections"]["P3"]["path"],1,reads
    if name=="guard":
        a,b=[r["selections"][k] for k in ("P3","reverse")]
        return (a["path"] if a["choice"]==b["choice"] else "hold"),2,reads
    if name=="post":name="fusion"
    return pred[name]["post"],int(name in ("fusion","fusion2"))*2,reads


def simulate(records,predictions,name,rate=None,charge_all=False,keep=True):
    """Replay offers sequentially. Never spend credits based on later wins or observed probe state."""
    n=len(records)
    phys_cap=n if rate is None else n*rate//100
    ledger=budget.CallBudget(rate=500 if rate is None else rate,episodes=n)
    use=tool_ticks=readouts=asks=0
    delta=[]
    traces=[]
    changes=defaultdict(int)
    ok=harm_clean=upper=fixable=0
    for r in records:
        pred=predictions[r["key"]]
        attempt=request(r,name,pred)
        asks+=int(attempt)
        proposal="S" if name=="H" else "R"
        eligible=attempt and use<phys_cap
        reserved=reserve(name)+budget.worst_case(proposal)
        if charge_all and eligible and ledger.spent+readouts+reserved>ledger.capacity:eligible=False
        offer=ledger.offer(proposal,r["first"]) if eligible else None
        accepted=bool(offer and offer["accepted"])
        if accepted:
            action,calls,extra=subsequent(r,name,pred)
            use+=1
        else:action,calls,extra="C",0,0
        assert action in r["paths"]
        steps=(20 if r["selected"]=="regrip" else 15)+TOOLS[action] if action in TOOLS else 0
        if action in TOOLS and r.get("second") is None:
            steps=min(steps,r["paths"][action]["steps"]-r["first"])
        assert 0<=steps<=40
        tool_ticks+=steps
        readouts+=extra
        settled=ledger.settle(offer,proposal if accepted else None,calls)
        assert not charge_all or ledger.spent+readouts<=ledger.capacity
        won=int(r["paths"][action]["success"])
        base=int(r["paths"]["C"]["success"])
        diff=won-base
        upper+=max(int(x["success"]) for x in r["paths"].values())
        fixable+=int(not base and any(v["success"] for a,v in r["paths"].items() if a!="H"))
        ok+=won
        delta.append(diff)
        changes[str(r["task"])]+=diff
        harm_clean+=int(diff<0 and r["condition"]=="clean")
        if keep:
            traces.append(dict(key=r["key"],plan=action,wanted=attempt,accepted=accepted,
                               calls=settled["charged"],extra=extra,tools=steps,win=won,delta=diff))
    assert use<=phys_cap
    return dict(n=n,ok=ok,gain=delta.count(1),harm=delta.count(-1),harm_clean=harm_clean,
                delta=sum(delta),pp=round(sum(delta)*100/n,3),interventions=use,requested=asks,
                calls=ledger.spent,reads=readouts,steps=tool_ticks,by_task=dict(changes),
                upper=upper,fixable=fixable,picks=traces)


def group_report(records,table,ids,predictions):
    """How often do two disturbance lengths produce an indistinguishable first snapshot?"""
    groups=defaultdict(dict)
    for r in records:groups[r["task"],r["seed"]][r["condition"]]=r
    pairs=[]
    for (task,seed),group in sorted(groups.items()):
        if not {"slip_long","slip_short"}<=group.keys():continue
        a,b=group["slip_short"],group["slip_long"]
        x,y=a["key"],b["key"]
        identical=bool(ids[x] and ids[x]==ids[y] and a["prefix"]==b["prefix"] and table[x].before==table[y].before)
        comparable=a["available"] and b["available"]
        if identical:
            assert a["selected"]==b["selected"] and a["alarm"]==b["alarm"]
            for k in predictions[x]:
                assert predictions[x][k]["gate"]==predictions[y][k]["gate"]
        result=dict(short=x,long=y,task=task,seed=seed,same=identical,post=comparable,
                    base_flip=table[x].outcomes["C"]!=table[y].outcomes["C"])
        if identical:
            # A precommitted retry is passed through the same mandatory guard at execution.
            # The stage-one choice cannot use the hidden remaining fault duration.
            options=[("C","C")]
            if comparable:
                for k in ("hold","P_retry","P_more"):
                    options.append(tuple(k if k in table[j].outcomes else "hold" for j in (x,y)))
                options.append(("B","B"))
            payoff=[(table[x].outcomes[l],table[y].outcomes[r]) for l,r in options]
            fixed=max(sum(v) for v in payoff)
            varied=sum(max(v[i] for v in payoff) for i in (0,1))
            result.update(common_ceiling=fixed,independent_ceiling=varied,
                          can_disagree=varied>fixed)
        if comparable:
            result.update(probe_diff=a["cues"]["probe"]["traces"][-1]!=b["cues"]["probe"]["traces"][-1],
                          p3_changed=a["choices"]["P3"]["choice"]!=b["choices"]["P3"]["choice"])
        pairs.append(result)
    return pairs


def draw_bootstrap(rows):
    # Each cluster contains all three conditions, not three independently sampled rows.
    lookup=defaultdict(lambda:defaultdict(list))
    for i,r in enumerate(rows):lookup[r["task"]][r["seed"]].append(i)
    if len(rows)!=72:return None
    block=np.asarray([[lookup[k][j] for j in sorted(lookup[k])] for k in sorted(lookup)])
    assert block.shape==(3,8,3)
    rng=np.random.default_rng(SEED)
    t=rng.integers(3,size=(4096,3,1))
    j=rng.integers(8,size=(4096,3,8))
    return block[t,j].reshape(4096,-1)


def analysis(folder):
    file=folder/"index.json"
    report=read(file)
    cases=report["cases"]
    if len(cases) not in (12,72):raise ValueError("full pilot or complete development dataset required")
    coverage(cases)
    session,ids=gather(folder,cases)
    estimates=rules.crossfit(session)
    alias=group_report(cases,session,ids,estimates)
    rng=random.Random(SEED)
    grid={}
    sample=draw_bootstrap(cases)
    for mode in METHODS:
        full=simulate(cases,estimates,mode)
        if sample is not None:
            delta=np.asarray([x["delta"] for x in full["picks"]])
            full["interval"]=[round(float(v),3) for v in np.quantile(delta[sample].mean(axis=1)*100.,[.025,.975])]
        grid[mode]=dict(free=full)
        for rate in BUDGETS:
            for key in (str(rate),str(rate)+"+"):
                grid[mode][key]=simulate(cases,estimates,mode,rate,charge_all=key.endswith("+"))
    # Order sensitivity with independent ledger resets. Same permutations for all methods.
    orders=[rng.sample(cases,len(cases)) for _ in range(128)]
    orders_full={}
    for name in METHODS:
        result=Counter(simulate(order,estimates,name,10,keep=False)["delta"] for order in orders)
        orders_full[name]={str(k):result[k] for k in sorted(result)}
    result=dict(schema=1,n=len(cases),evidence=digest(file),
                source={p.name:digest(p) for p in map(Path,(__file__,rules.__file__,budget.__file__))},
                settings=dict(seed=SEED,prior=rules.PRIOR,margin=rules.MIN_GAIN,bandwidth=rules.BANDWIDTH),
                methods=grid,folds=estimates,aliases=alias,shuffles=orders_full)
    write(folder/"policies.json",result)
    print("counterfactual replay",len(cases),"observationally identical",sum(r["same"] for r in alias))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--preview",action="store_true")
    args=p.parse_args()
    analysis(PREVIEW if args.preview else OUTPUT)
