"""Audit cached Fast-RUA decisions against both physics branches, after model inference."""
from __future__ import annotations
import json
import multiprocessing as mp
from statistics import median
from .catalog import create
from .common import ASSETS
from .cup_policy import CACHE, STORE, key
from .evaluate import save, world_for, digest


def policy(check,data,other,mode):
    baseline="inspect" if check["peak"]>1 else "reuse"
    if mode=="rule":return baseline
    if mode in ("reuse","inspect"):return mode
    # Exchanging the peak exchanges the exact prompts because both old images
    # and the target state of each pair are equal. No future image is reused.
    if mode=="permuted":return other["jepa"]["normal"]
    if mode=="consensus":
        pick=data["jepa"]["tool"]
        return baseline if pick=="fallback" else pick
    m,order=mode.split("_")
    return data[m][order]


def verify(r):
    w=world_for("home",r["scenario"],"flash",r["seed"])
    w.cup_selector="rua"
    while not w.terminal:w.advance()
    if w.advice is None or w.advice["digest"]!=r["digest"] or not w.advice["matched"]:
        raise RuntimeError(("index miss",r["seed"],r["scenario"],w.advice))
    return dict(ok=int(w.terminal=="success"),hand_attempts=w.attempts["grasp"],turns=w.fine_checks,tool=w.advice["tool"])


def main():
    e=json.loads((STORE/"evidence.json").read_text())
    r=json.loads((STORE/"pairs.json").read_text())
    inf=json.loads((STORE/"decisions.json").read_text())
    choices=inf.pop("proposals")
    raw=json.loads((STORE/"raw.json").read_text())
    assert len(e)==len(r)==len(choices) and len(raw)==inf["calls"]
    inf.update(median_ms=round(median(q["ms"] for q in raw.values()),1),source=digest(CACHE))
    fields=("normal","shift")
    modes=("reuse","inspect","rule","blind_normal","blind_reverse","jepa_normal","jepa_reverse","permuted","consensus")
    table={scenario:{} for scenario in fields}
    create("home")
    with mp.get_context("fork").Pool(6) as pool:
        replay=pool.map(verify,r)
    for i,(before,row) in enumerate(zip(e,r)):
        assert key(before)==row["digest"] and r[i^1]["seed"]==row["seed"]
        data=choices[row["digest"]]
        twin=choices[r[i^1]["digest"]]
        assert twin["blind"]==data["blind"]
        row["peak"]=before["peak"]
        row["votes"]=data
        out=table[row["scenario"]]
        selected={k:policy(before,data,twin,k) for k in modes}
        for mode,act in selected.items():
            result=row["results"][act]
            item=out.setdefault(mode,dict(n=0,ok=0,probes=0,repeated=0,total_checks=0,falls=0))
            item["n"]+=1;item["ok"]+=result["ok"]
            item["probes"]+=int(act=="inspect")
            item["repeated"]+=max(0,result["hand_attempts"]-1)
            item["total_checks"]+=result["turns"]
            item["falls"]+=result["fall"]
        preferred=row["results"][selected["consensus"]]
        for k in ("ok","hand_attempts","turns"):
            if replay[i][k]!=preferred[k]:raise ValueError(("replay differs",i,k))
        row["applied"]=selected["consensus"]
    inf["agreement"]={m:sum(x[m]["normal"]==x[m]["reverse"] for x in choices.values()) for m in ("blind","jepa")}
    report=dict(**inf,n=len(e),summary=table,validations=len(replay))
    save(STORE/"report.json",report)
    save(ASSETS/"cup-choices.json",dict(**report,records=r))
    print("decisions",len(r),"agreement",inf["agreement"],"median ms",inf["median_ms"])
    for m in modes:print(m,*[(ch,*[table[ch][m][k] for k in ("probes","repeated","ok")]) for ch in fields])


if __name__=="__main__":main()
