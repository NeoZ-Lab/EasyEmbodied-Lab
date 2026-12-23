"""Model visualizations use tested snapshots, actual prompts and legal actions only."""
import base64
from collections import Counter
from copy import deepcopy
import gzip
from hashlib import sha256
import json
import re
import threading

from fastapi.testclient import TestClient
import numpy as np
import pytest

from playground import model_demo as demo
from playground.doctor import model_comparison
from playground.server import app

pytestmark=pytest.mark.skipif(not (demo.FOLDER/"index.json").is_file(),reason="optional model comparison is absent")


def stored(key):
    return json.loads(gzip.decompress((demo.FOLDER/(key+".bin.gz")).read_bytes()))


def test_model_pack_and_causal_forecasts():
    manifest=demo.read(demo.FOLDER/"index.json")
    assert "276" in model_comparison()
    assert len(demo.bank())==len(manifest["cases"])==108
    points=ballots=paths=0
    for name,meta in manifest["cases"].items():
        c=stored(name)
        hand=c["hand"]
        assert demo.valid_key(name) and meta["id"]==name==c["id"]
        assert c["digest"]==demo.evidence_digest(hand,c["evidence"])==meta["digest"]
        assert c["samples"][-1]["f"]==c["frame"]==c["prefix"][-1]["f"]
        assert not ({"seed","outcome","ok","final","paths","fault","challenge","case","methods"} & c["evidence"].keys())
        assert c["latent"][-1]["f"]==c["frame"]
        assert c["frame"]==(546 if hand else 72)
        assert c["source"]=="record"
        assert c["start"]==meta["start"]
        times=list(range(c["frame"]-33,c["frame"]+1))
        assert [r["f"] for r in c["latent"]]==times
        a=np.array([r["predicted"] for r in c["latent"]])
        b=np.array([r["observed"] for r in c["latent"]])
        errors=np.sqrt(np.mean((a-b)**2,axis=1))
        assert np.allclose(errors,[r["rmse"] for r in c["latent"]],rtol=2.e-6)
        for i,r in enumerate(c["latent"]):
            assert r["issued"]==r["f"]-3
            assert r["threshold"]>0
            if not hand or i>=3:
                score=np.mean(errors[i-3:i+1]) if hand else errors[i]
                assert r["ratio"]==pytest.approx(score/r["threshold"],rel=2.e-6)
        if hand:
            assert c["evidence"]["ratio"]==round(r["ratio"],5)
        else:
            assert c["evidence"]["scores"]==[round(min(6.,r["ratio"]),3) for r in c["latent"][-19:]]
        old,raw=demo.bank()[name]
        votes=demo.normalized_pair(raw,hand)
        demo.attach_prompts(votes,hand,c["evidence"])
        assert votes==c["ballots"]
        for kind,lines in votes.items():
            assert lines[0]["order"]==lines[1]["order"][::-1]
            for rec in lines:
                text=rec["text"]
                assert ("No dynamics prediction" in text)==(kind=="without")
                assert rec["choice"]==rec["ties"][0] and rec["choice"] in rec["order"]
                assert (demo.finger_policy.fingerprint([text,c["evidence"]["views"]]) if hand else
                        sha256(text.encode()).hexdigest())==rec["prompt"]
                ballots+=1
        assert c["methods"]==demo.decisions(hand,c["evidence"],votes)==meta["methods"]
        for action,p in c["paths"].items():
            assert p["end"]==c["frame"]+len(p["tail"])
            assert all(r["f"]==c["frame"]+i for i,r in enumerate(p["tail"],1))
            assert bool(p["tail"][-1]["result"]=="success")==p["ok"]
            assert p["seconds"]==round(p["end"]/c["hz"],2)
            assert {k:p[k] for k in meta["paths"][action]}==meta["paths"][action]
            if hand:assert p["final"]==old["trials"][action]["final"]
            paths+=1
        points+=len(times)
    assert (points,ballots,paths)==(3672,432,276)


def test_decisions_explain_success_failure_and_veto():
    table=demo.read(demo.FOLDER/"index.json")
    cases=table["cases"]
    switch=cases["shift-1"]
    assert switch["methods"]["mixed"]==dict(action="inspect",reason="fallback")
    assert switch["methods"]["no_jepa"]["action"]=="reuse"
    assert not switch["paths"]["reuse"]["ok"] and switch["paths"]["inspect"]["ok"]
    bad=cases["shift-447"]
    assert bad["methods"]["mixed"]==dict(action="reuse",reason="agreed")
    assert bad["methods"]["jepa"]["action"]=="inspect"
    assert not bad["paths"]["reuse"]["ok"] and bad["paths"]["inspect"]["ok"]
    stuck=cases["g1-6"]
    assert stuck["methods"]["mixed"]==dict(action="hold",reason="agreed")
    assert stuck["methods"]["jepa"]["action"]=="align"
    assert stuck["paths"]["align"]["seconds"]-stuck["paths"]["hold"]["seconds"]==pytest.approx(2.92)
    assert cases["g1-3"]["methods"]["mixed"]==dict(action="align",reason="veto")
    assert cases["g1-2"]["methods"]["mixed"]==dict(action="lift",reason="quiet")
    assert stored("g1-0")["ballots"]["with"][1]["ties"]==["hold","lift"]
    for kind,counts in (("normal",(24,24,24)),("shift",(17,23,24)),("g1",(60,60,60))):
        assert tuple(table["stats"][kind][k]["ok"] for k in ("no_jepa","mixed","jepa"))==counts
        keys=[k for k in cases if k.startswith(kind+"-")]
        rows=[cases[k] for k in keys]
        for method,pair in table["paired"][kind].items():
            assert demo.matched(rows,method)==pair
            assert len(pair["helped"])-len(pair["harmed"])==counts[1]-table["stats"][kind][method]["ok"]
    assert table["paired"]["g1"]["geometry"]["changed"]==[]
    assert table["paired"]["shift"]["jepa"]["harmed"]==["shift-447"]
    assert len(table["paired"]["shift"]["mask"]["helped"])==6
    assert Counter(c["methods"]["mixed"]["reason"] for c in cases.values() if c["hand"])=={
        "agreed":12,"quiet":13,"disagree":13,"veto":22}


def test_offline_model_assets_and_weights():
    manifest=demo.read(demo.FOLDER/"index.json")
    page=(demo.FOLDER/"EasyEmbodied-Lab.html").read_text()
    for s in ("作者ZZH","EasyEmbodied Lab","connect-src 'none'",'id="lang"',"recomputeJEPA","modelEn","mlCompare"):
        assert s in page
    def payload(key):
        return json.loads(re.search('<script id="'+key+'" type="application/json">(.+?)</script>',page,re.S)[1])
    menu=payload("settings")
    items=payload("assets")
    assert tuple(menu["cases"])==demo.FEATURED
    assert menu["stats"]==manifest["stats"] and menu["paired"]==manifest["paired"]
    for key in demo.FEATURED:
        assert sha256(base64.b64decode(items[key])).hexdigest()==manifest["cases"][key]["sha"]
    for kind,source in demo.WEIGHTS.items():
        data=base64.b64decode(items[kind+"/predictor"])
        assert sha256(data).hexdigest()==manifest["weights"][kind]["sha"]
        layers=json.loads(gzip.decompress(data))
        with np.load(source,allow_pickle=False) as original:
            for name,v in layers.items():
                assert name!="metadata" and not name.startswith("check_")
                array=np.frombuffer(base64.b64decode(v["data"]),dtype="<f4").reshape(v["shape"])
                assert np.array_equal(array,original[name])


@pytest.mark.parametrize("name",["shift-1","g1-6"])
def test_rebuild_from_frozen_decision(name):
    expected=stored(name)
    actual=demo.replay(name)
    assert actual["digest"]==expected["digest"] and actual["start"]==expected["start"]
    assert actual["methods"]==expected["methods"]
    assert actual["samples"]==expected["samples"]
    for k,v in actual["paths"].items():
        assert v["final"]==expected["paths"][k]["final"]
        assert [s["pose"] for s in v["tail"]]==[s["pose"] for s in expected["paths"][k]["tail"]]


def test_reject_bad_scores_and_missing_evidence():
    _,raw=demo.bank()["shift-1"]
    bad=deepcopy(raw)
    bad["with"][0]["scores"]["reuse"]=float("nan")
    with pytest.raises(ValueError):demo.normalized_pair(bad,False)
    broken=deepcopy(demo.normalized_pair(raw,False))
    broken["with"][0]["prompt"]="0"*64
    with pytest.raises((KeyError,ValueError)):demo.attach_prompts(broken,False,{})
    for name in (None,0,"shift-01","../hidden","g1--1","g1-٥","arm-1","normal-3000","shift-1/.."):
        assert not demo.valid_key(name)
    closed=threading.Event()
    closed.set()
    with pytest.raises(InterruptedError):demo.check_stop(closed)


def test_served_lab_files():
    base="http://127.0.0.1:7861"
    with TestClient(app,base_url=base,headers={"Origin":base}) as client:
        page=client.get("/").text
        assert "EasyEmbodied Lab" in page and "作者ZZH" in page
        assert '#/models' in page and 'id="lang"' in page
        for key in ("models.js","models.css","modelroom.js","predictor.js","i18n.js","siteEn.js","modelEn.js"):
            assert client.get("/static/"+key).status_code==200
        index=client.get("/showcase/models/index.json").json()
        for name in ("g1-6","shift-447"):
            response=client.get("/showcase/models/"+name+".bin.gz")
            assert response.status_code==200
            assert sha256(response.content).hexdigest()==index["cases"][name]["sha"]
