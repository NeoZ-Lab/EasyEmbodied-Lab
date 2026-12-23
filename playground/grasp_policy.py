"""Two sequential, causal decisions evaluated using recorded fork outcomes.

Only sensor summaries actually available at each decision cross the inference
boundary. Outcome labels are used in fit() and in evaluation, never in act().
"""
from __future__ import annotations
from dataclasses import dataclass
import math
import numpy as np

HOLD="hold"
ALT=("P_retry","P_more")
FAMILIES=("state","jepa","fusion")
PRIOR=1.0
BANDWIDTH=1.
MIN_GAIN=.02


@dataclass(frozen=True)
class Before:
    allowed:bool
    base:tuple
    jepa:tuple
    def features(self,family):return self.base+(self.jepa if family!="state" else ())


@dataclass(frozen=True)
class After:
    retry:bool
    more:bool
    base:tuple
    jepa:tuple
    margins:tuple
    def legal(self):return (HOLD,)+(("P_retry",) if self.retry else ())+(("P_more",) if self.more else ())
    def features(self,family):
        return self.base+(self.jepa if family!="state" else ())+(
            self.margins if family=="fusion" else ())


@dataclass(frozen=True)
class Row:
    task:int
    seed:int
    before:Before
    after:After|None
    # Ground truth kept in training examples, never accepted as an argument to act.
    outcomes:dict


def first(points,signals,selected):
    """Take precisely the current visible state and the previous five samples."""
    if not selected:return Before(False,(),())
    now=points[-1]
    then=points[0]
    if len(points)!=6 or then["step"]+5!=now["step"]:raise ValueError("sample window")
    h=np.array([p["xyz_mm"] for p in points])
    delta=h[-1]-h[0]
    state=(float(now["gap"]),float(then["gap"]),float(delta[2]),
           float(np.linalg.norm(delta[:2])),float(np.mean([p["command"][6] for p in points[1:]])))
    forecast=tuple(math.log1p(max(0.,float(signals.get(key) or 0.))) for key in ("e5","e31"))
    return Before(True,state,forecast)


def last(before,after,e5,guard,votes):
    """Everything here is first available after the five-step closing probe."""
    geom=(before["gap"],after["gap"],after["gap"]-before["gap"],after["z"]-before["z"])
    raw=tuple(votes[k]["scores"] for k in ("P3","reverse"))
    # Align by tool identity, not letter. Retain disagreement magnitude as a feature.
    margins=tuple((s["retry_grasp"]-s["handback"],s["close"]-s["handback"]) for s in raw)
    aligned=tuple(.5*(a+b) for a,b in zip(*margins))+tuple(abs(a-b) for a,b in zip(*margins))
    return After(guard["retry_after"],guard["hold_after"],geom,(math.log1p(float(e5)),),aligned)


class LocalRisk:
    """Distance-weighted rates of saving and harming a trial, with symmetric shrinkage."""
    def __init__(self,pairs):
        self.count=len(pairs)
        if not self.count:return
        samples,diff=zip(*pairs)
        self.x=np.asarray(samples,float)
        self.spread=np.maximum(self.x.std(axis=0),.001)
        self.y=np.asarray(diff,int)
        assert np.isfinite(self.x).all() and np.isin(self.y,[-1,0,1]).all()

    def estimate(self,query,penalty):
        if not self.count:return dict(score=0.,save=0.,harm=0.,mass=0.)
        z=np.clip((np.asarray(query,float)-self.x)/self.spread,-4.,4.)
        w=np.exp(-.5*np.mean(z*z,axis=1)/(BANDWIDTH**2))
        mass=float(w.sum())
        # One virtual trial of each kind: improved, unchanged, worse.
        total=mass+3*PRIOR
        save=(float(w[self.y==1].sum())+PRIOR)/total
        harm=(float(w[self.y==-1].sum())+PRIOR)/total
        return dict(score=save-penalty*harm,save=save,harm=harm,mass=mass)


class Suffix:
    def __init__(self,family,penalty,rows):
        self.family=family
        self.penalty=penalty
        self.table={}
        for tag in ALT:
            pairs=[(r.after.features(family),int(r.outcomes[tag])-int(r.outcomes[HOLD]))
                   for r in rows if r.after is not None and tag in r.after.legal()]
            self.table[tag]=LocalRisk(pairs)

    def act(self,after:After):
        rates={tag:self.table[tag].estimate(after.features(self.family),self.penalty)
               for tag in ALT if tag in after.legal()}
        ranked=sorted(rates,key=lambda tag:-rates[tag]["score"])
        selected=HOLD
        if ranked and rates[ranked[0]]["score"]>MIN_GAIN:
            if len(ranked)==1 or rates[ranked[0]]["score"]>rates[ranked[1]]["score"]+1.e-8:
                selected=ranked[0]
        return selected,rates


def fit(family,penalty,rows):
    """Cross-fit stage two by leaving out the entire initial configuration, including all fault lengths."""
    if family not in FAMILIES or penalty not in (1,2):raise ValueError("unexpected policy")
    valid=[r for r in rows if r.before.allowed]
    folds={}
    pairs=[]
    for r in valid:
        group=(r.task,r.seed)
        if group not in folds:
            folds[group]=Suffix(family,penalty,[x for x in valid if (x.task,x.seed)!=group])
        if r.after is None:
            # Executing a prefix can terminate before any second decision.
            chosen=HOLD if HOLD in r.outcomes else "B"
        else:chosen=folds[group].act(r.after)[0]
        pairs.append((r.before.features(family),int(r.outcomes[chosen])-int(r.outcomes["C"])))
    return Policy(family,penalty,LocalRisk(pairs),Suffix(family,penalty,valid))


@dataclass(frozen=True)
class Policy:
    family:str
    penalty:int
    gate:LocalRisk
    suffix:Suffix

    def act(self,before:Before):
        if not before.allowed:return False,{}
        rates=self.gate.estimate(before.features(self.family),self.penalty)
        return rates["score"]>MIN_GAIN,rates

    def resume(self,after:After):return self.suffix.act(after)


def crossfit(items):
    """Hold out all initial states, all conditions and every outcome of the target task."""
    tasks=sorted({r.task for r in items.values()})
    results={k:{} for k in items}
    for t in tasks:
        train=[r for r in items.values() if r.task!=t]
        if len({r.task for r in train})!=2:raise ValueError("expected two source tasks")
        for family in FAMILIES:
            for penalty in (1,2):
                name=family if penalty==1 else family+"2"
                policy=fit(family,penalty,train)
                for key,r in items.items():
                    if r.task!=t:continue
                    take,rates=policy.act(r.before)
                    # Evaluate the second-stage selector on every available probe for a separate ablation.
                    post,other=policy.resume(r.after) if r.after else (None,{})
                    results[key][name]=dict(take=take,gate=rates,post=post,risk=other,sources=[i for i in tasks if i!=t])
    return results
