"""Recompute the public tables from the actual run files, without GPU or API."""
import json
from collections import defaultdict
from fastapi.testclient import TestClient

from playground.common import ROOT, ASSETS, HERE
from playground.cup_policy import CACHE, STORE, key, votes
from playground.evaluate import audit_files, digest, compare
from playground.plans import frozen
from playground.server import app, new_trial
from playground.transfer import fit, evaluate


def read(path):return json.loads(path.read_text())


def test_release_is_paired_and_generated_by_current_controllers():
    summary=read(ASSETS/"review.json")
    rows=read(ASSETS/"runs.json")
    assert summary["records_sha"]==digest(ASSETS/"runs.json")
    assert summary["sha"]==audit_files()
    for robot in ("go2","g1"):
        actor=summary["sha"][f"policies/{robot}.npz"]
        predictor=summary["sha"][f"policies/state-v2/{robot}.npz"]
        assert actor!=predictor
    assert all(frozen(k)["id"]==v for k,v in summary["frozen"].items())
    assert len(rows)==summary["count"]==len({(r["scene"],r["challenge"],r["seed"],r["policy"]) for r in rows})
    assert compare(rows)==summary["summary"]
    for r in rows:
        assert summary["start"]<=r["seed"]<summary["start"]+summary["n"]
        if r["scene"]=="piano":assert 0<=r["f1"]<=1


def test_precomputed_decisions_depend_only_on_captured_evidence():
    r=read(ASSETS/"cup-choices.json")
    assert r["controller"]==digest(HERE/"cup_infer.py")
    assert r["source"]==digest(CACHE)
    ev=read(STORE/"evidence.json")
    assert r["n"]==r["validations"]==len(ev)==len(r["records"])==len(votes())
    assert r["calls"]==len(read(STORE/"raw.json"))
    ok=defaultdict(int)
    for i,d in enumerate(r["records"]):
        observed=ev[i]
        assert set(observed)=={"schema","views","wrist_size","image_ages","estimated_xyz_mm","scores","peak"}
        assert observed["peak"]==max(observed["scores"]) and len(observed["scores"])==19
        assert min(observed["image_ages"])>0
        assert key(observed)==d["digest"]
        paired=ev[i^1]
        assert all(paired[k]==observed[k] for k in observed if k not in {"scores","peak"})
        assert d["votes"]["blind"]==r["records"][i^1]["votes"]["blind"]
        a=votes()[d["digest"]]
        assert set(a)=={"tool","normal","reverse"}
        assert all(d["votes"]["jepa"][k]==v for k,v in a.items())
        if a["normal"]!=a["reverse"]:
            assert a["tool"]=="fallback"
            assert d["applied"]==("inspect" if observed["peak"]>1. else "reuse")
        else:assert d["applied"]==a["tool"]==a["normal"]
        ok[d["scenario"]]+=d["results"][d["applied"]]["ok"]
    for k,v in ok.items():assert r["summary"][k]["consensus"]["ok"]==v


def test_evidence_miss_uses_local_predictor():
    tl,_=new_trial(dict(scene="home",challenge="routine",seed=841,mode="rua"))
    while not tl.world.terminal and not tl.world.advice:tl.advance()
    a=tl.world.advice
    assert a and not a["matched"] and a["tool"]=="fallback" and tl.world.fine_checks==1


def test_transfer_threshold_fitted_on_source_only():
    meta=read(ASSETS/"transfer.json")
    assert all(digest(HERE/(k+".py"))==v for k,v in meta["hashes"].items())
    rows=read(ASSETS/"transfer-pairs.json")
    src=[r for r in rows if r["group"]=="source"]
    held=[r for r in rows if r["group"]=="test"]
    assert {r["scene"] for r in src}=={"go2"} and {r["scene"] for r in held}=={"g1"}
    assert all(2.7<=r["gate"]<=3.0 for r in src)
    assert all(r["gate"]<2.7 or r["gate"]>3.0 for r in held)
    assert len(rows)==len({r["seed"] for r in rows})
    cutoff=fit(src)
    assert cutoff==meta["policies"]["source"]["threshold"]
    for name,entry in meta["experiments"]["test"].items():
        assert evaluate(held,entry["threshold"])==entry,name


def test_portable_artifact_and_range_downloads():
    path=ROOT/"offline/Embodied-replay.html"
    assert digest(path)==(ROOT/"offline/replay.sha256").read_text().split()[0]
    with TestClient(app,base_url="http://127.0.0.1:7861") as client:
        res=client.get("/download/replay")
        assert "attachment" in res.headers["content-disposition"]
        assert res.content==path.read_bytes()
        assert "content-encoding" not in res.headers
        videos=set(client.get("/api/index").json()["movies"])
        assert {"arm","home","go2","g1","piano","fork","highlights"}<=videos
        for k in videos:
            fname=f"{k}.mp4"
            res=client.get("/showcase/"+fname,headers={"Range":"bytes=44-8369","Accept-Encoding":"gzip"})
            assert res.status_code==206 and res.content==(ROOT/"showcase"/fname).read_bytes()[44:8370]
            assert "content-encoding" not in res.headers
            assert res.headers["x-frame-options"]=="DENY"
