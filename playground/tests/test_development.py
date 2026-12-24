"""Counterfactual families and causal inputs of the offline LIBERO diagnostics."""
from collections import Counter
import json
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from playground import dev_assets as files
from playground import dev_report as report
from playground import dev_vote as model
from playground.server import app
from paths import CODE
from paths.legacy import matches_source


def sample(value=0,shift=0,residual=.1):
    before=np.array([-.1,.04,1.04,0.,0.,0.,.012,-.012])
    after=before.copy()
    after[2]+=.01*shift
    after[6:]=[.0005,-.0005] if shift else [.01,-.01]
    image=np.zeros((4,4,3),np.uint8)
    return dict(instruction="move the bowl",first="regrip",source=90,remaining=20,state_before=before,
                state_after=after,e5=residual,front_before=image,wrist_before=image+1,
                front_after=image+2+value,wrist_after=image+3+value)


def inputs(r,mask,donor=None):return model.fingerprint(model.packet(r,donor,mask))


def test_causal_masks_before_after_and_donor():
    before=sample()
    state=sample(shift=1)
    visual=sample(value=1)
    latent=sample(residual=.8)
    for mode in ("P0","D"):
        assert inputs(before,mode)==inputs(state,mode)==inputs(visual,mode)==inputs(latent,mode)
    assert inputs(before,"P1")!=inputs(state,"P1")
    assert inputs(before,"P1")==inputs(visual,"P1")
    assert inputs(before,"P2")!=inputs(visual,"P2")
    assert inputs(before,"P2")==inputs(latent,"P2")
    assert inputs(before,"P3")!=inputs(latent,"P3")
    assert inputs(before,"P3")==inputs(latent,"swap",before)
    assert inputs(before,"mask")!=inputs(state,"mask")
    assert inputs(before,"mask")==inputs(visual,"mask")
    assert inputs(before,"P3")!=inputs(before,"reverse")


def test_donor_is_a_different_case_of_the_same_skill():
    a,b,c=sample(),sample(),sample()
    c["first"]="close"
    assert model.peer("a",{"a":a,"b":b,"c":c})=="b"
    assert model.peer("c",{"a":a,"b":b,"c":c}) is None
    assert "a/swap" not in model.requests({"a":a})
    assert len(model.requests({"a":a,"b":b}))==16


def test_guards_respect_missing_skills():
    traces={"B":{},"C":{},"hold":{}}
    sample=dict(paths=traces,available=True,alarm="R")
    choose={name:dict(choice="retry_grasp") for name in model.MASKS}
    action=report.resolve(sample,choose)
    assert action["P3"]["guarded"] and action["P3"]["path"]=="hold"
    assert action["D"]["guarded"] and action["D"]["path"]=="B"
    assert action["alarm"]["path"]=="hold"
    traces["P_retry"]={}
    assert report.resolve(sample,choose)["alarm"]["path"]=="P_retry"
    sample.update(alarm="C")
    assert report.resolve(sample,choose)["alarm"]["path"]=="C"


@pytest.fixture(scope="module")
def records():
    if not files.PUBLIC.is_file():pytest.skip("development media not installed")
    return report.read(files.PUBLIC)


def test_released_observations_and_identity(records):
    assert not records["preview"]
    assert matches_source(report.__file__,records["report"])
    assert matches_source(CODE/"playground/development.py",records["source"])
    cases=records["cases"]
    assert records["counts"]["n"] in (12,72)
    assert records["counts"]==report.aggregate(cases)
    report.coverage(cases)
    assert len({r["task"] for r in cases})==3
    expected=Counter({"slip_long":6,"slip_short":3,"clean":3})
    assert Counter(r["condition"] for r in cases[:12])==expected
    if len(cases)==72:
        assert Counter(r["condition"] for r in cases)==Counter(dict.fromkeys(expected,24))
        assert records["groups"]["extra"]==report.aggregate(cases[12:])
    assert records["groups"]["pilot"]==report.aggregate(cases[:12])
    for i,r in enumerate(cases):
        assert r["key"]==f"d{i+1:02}"
        assert files.lookup(r["key"])["initial"]==r["initial"]
        if r["first"] is not None:assert r["aa"] is True and r["onset"]+5<=r["first"]<r["onset"]+20
        if r["available"]:
            assert r["probe"]==r["second"]+5
            assert set(model.MASKS)-{"swap"}<=r["choices"].keys()
            assert r["guard"]["retry_after"]==("P_retry" in r["paths"])
            assert r["guard"]["retry_before"]==("D_retry" in r["paths"])
            assert r["second"]-r["first"] in (15,20)
        assert report.resolve(r,r["choices"])==r["selections"]
        for k,v in r["selections"].items():
            if not v["fallback"] and k in model.MASKS:
                assert (report.join(k,v["choice"]) not in r["paths"])==v["guarded"]


def test_anchor_media_and_visible_signatures(records):
    for r in records["cases"]:
        folder=files.DEV/r["key"]
        tracks={}
        for name,meta in r["paths"].items():
            trace=folder/(name+".json")
            assert model.digest(trace)==meta["compact"]
            assert model.digest(folder/(name+".mp4"))==meta["video"]
            rows=tracks[name]=report.read(trace)["rows"]
            assert all(x["step"]==i for i,x in enumerate(rows))
            assert len(rows)-1==meta["steps"]<=220
            assert bool(rows[-1]["success"])==bool(meta["success"])
            assert sum(r["stage"] in ("close","regrip","retry_grasp") for r in rows)<=40
        for a in r["anchors"]:
            t=a["frame"]
            seq={tuple(x["signature"] for x in tracks[k][:t+1]) for k in a["tracks"]}
            assert len(seq)==1 and next(iter(seq))[-1]==a["signature"]
            assert len(a["digest"])==64


def test_no_private_state_or_unscheduled_cases(records):
    for k in ("d00","d1","d73","../d01","preflight",None,1):
        with pytest.raises(ValueError):files.lookup(k)
    origin="http://127.0.0.1:7861"
    with TestClient(app,base_url=origin,headers={"Origin":origin}) as c:
        assert c.get("/api/index").json()["development"]
        assert c.get("/studydata/index.json").json()["counts"]==records["counts"]
        for p in ("evidence.npz","after.npz","A.json","summary.json","first.npz"):
            assert c.get("/studydata/d01/"+p).status_code==404
        assert c.get("/studydata/d01/C.mp4",headers={"Range":"bytes=0-5"}).status_code==206
