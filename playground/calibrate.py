"""Calibrate observable, phase-conditioned monitor thresholds on clean development episodes."""
from __future__ import annotations
from collections import defaultdict
import json
import multiprocessing as mp

import numpy as np

from .catalog import create
from .predict import attach, bucket
from .spec import OUT, FAMILIES


def group(scene,seed):
    setup="normal"
    if scene=="piano":setup="clean"
    elif scene=="arm" and seed%3==0:setup="layout"
    elif scene in ("go2","g1") and seed%5==0:setup="clear"
    elif scene=="g1" and seed%8==1:setup="station"
    return setup


def sample(arg):
    scene,seed=arg
    w=attach(create(scene,seed,"auto",group(scene,seed)))
    values=defaultdict(list)
    while not w.terminal:
        w.advance()
        if w.monitor.score is not None:
            values[bucket(w)].append(w.monitor.score)
    return scene,values


def main():
    phase_scene=("home","arm","go2","g1")
    for s in phase_scene:create(s)
    combined={s:defaultdict(list) for s in phase_scene}
    jobs=[(s,n) for n in range(1080,1096) for s in phase_scene]
    with mp.get_context("fork").Pool(6) as pool:
        for s,values in pool.imap_unordered(sample,jobs):
            for k,u in values.items():combined[s][k].extend(u)
    tables={}
    for s,items in combined.items():
        minimum=.035 if s in ("home","arm") else .11
        tables[s]={k:dict(n=len(u),threshold=round(float(max(minimum,np.quantile(u,.9975)*1.20)),6))
                   for k,u in sorted(items.items()) if len(u)>=32}
        print(s,len(tables[s]),sum(len(x) for x in items.values()))
    out=dict(seeds=[1080,1095],q=.9975,factor=1.20,scenes=tables)
    (OUT/"thresholds.json").write_text(json.dumps(out,indent=2))


if __name__=="__main__":main()
