"""Local-only REST, websocket and branch integrity tests. No API key is required."""
import gzip
import hashlib
import json
from pathlib import Path
import pytest

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from playground.common import ASSETS, ROOT, HERE
from playground.catalog import SCENES
from playground.plans import plans_public, registry
from playground.server import app, hand_command, FORK, new_trial

BASE="http://127.0.0.1:7861"
WS="ws://127.0.0.1:7861/live"


@pytest.fixture(scope="module")
def client():
    with TestClient(app,base_url=BASE,headers={"Origin":BASE}) as c:
        yield c


def test_runtime_is_local_and_scenes_complete(client):
    assert client.get("/").status_code==200
    health = client.get("/api/health").json()
    assert health["ready"] and health["studio"] == "EasyEmbodied-Lab"
    assert health["instance"]
    index=client.get("/api/index").json()
    assert set(SCENES)==set(index["packs"])
    assert set(SCENES)|{"fork"}==set(index["plans"])
    extra={"store","search","pallet","supper","octaves","encore","relay","stance","transfer","fingers","fixcup","upright"}
    assert set(index["plans"])|extra==set(index["thumbs"])
    assert set(index["thumbs"])|{"highlights","extended"}==set(index["movies"])
    for name in index["thumbs"]:
        thumb=client.get("/gallery/"+name+".webp")
        assert thumb.status_code==200 and thumb.content[8:12]==b"WEBP"
    assert set(plans_public())==set(index["plans"])
    assert client.get("/pack/other").status_code==404
    assert client.get("/api/index",headers={"host":"unrelated.invalid"}).status_code==400
    assert client.get("/static/%2e%2e/plans.py").status_code==404
    assert client.get("/vendor/build/three.module.js").status_code==200
    for scene in SCENES:
        response=client.get("/pack/"+scene)
        assert response.status_code==200
        length=int.from_bytes(response.content[:4],"little")
        descriptor=json.loads(response.content[4:4+length])
        assert descriptor["scene"]==scene
        assert len(descriptor["bodies"])==index["packs"][scene]["nb"]
        assert client.get("/pack/"+scene,headers={"If-None-Match":response.headers["ETag"]}).status_code==304


def test_flash_is_frozen_and_permuted(client):
    plans=plans_public()
    assert len(registry()["runs"])==12
    assert all(x["source"]=="flash" and len(set(x["votes"]))==1 for x in plans.values())
    p=client.get("/api/index").text
    for value in ("Bearer ","Authorization","EASYEMBODIED_FLASH","api_key","access_token","sk-"):
        assert value not in p


@pytest.mark.parametrize("scene",list(SCENES))
def test_simulate_pause_branch_and_step(client,scene):
    with client.websocket_connect(WS) as ws:
        ws.send_json(dict(scene=scene,seed=2,mode="flash"))
        ready=ws.receive_json()
        assert ready["type"]=="ready" and ready["paused"] and ready["state"]["f"]==0
        assert len(ready["info"]["bodies"])==ready["info"]["nb"]
        def req(op,value=None):
            ws.send_json(dict(op=op,value=value))
            return ws.receive_json()
        assert req("speed",2.)["speed"]==2.
        frames=[req("step") for i in range(11)]
        assert req("rewind",12)["type"]=="warning"
        branch=req("rewind",8)
        assert branch["type"]=="branch" and branch["rev"]==1 and branch["paused"]
        assert branch["state"]["pose"]==frames[7]["state"]["pose"]
        next=req("step")["state"]
        assert next["pose"]==frames[8]["state"]["pose"] and next["forecast"]==frames[8]["state"]["forecast"]
        assert not req("play")["paused"]
        assert ws.receive_json()["state"]["f"]>=10
        paused=req("pause")
        while not paused["paused"]:paused=ws.receive_json()
        assert paused["paused"]
        assert req("ping")=={"type":"pong"}


def test_two_tabs_and_reconnect(client):
    with client.websocket_connect(WS) as a,client.websocket_connect(WS) as b:
        for s in (a,b):
            s.send_json(dict(scene="arm"))
            assert s.receive_json()["state"]["f"]==0
        a.send_json(dict(op="manual"))
        assert a.receive_json()["state"]["mode"]=="manual"
        b.send_json(dict(op="step"))
        assert b.receive_json()["state"]["mode"]=="auto"
    with client.websocket_connect(WS) as a:
        a.send_json(dict(scene="arm"))
        r=a.receive_json()
        assert r["state"]["f"]==0 and r["state"]["mode"]=="auto" and r["paused"]


@pytest.mark.parametrize("req",[dict(scene="arm",seed=True),dict(scene="unknown"),
                                 dict(scene="piano",seed=10000),dict(scene="home",mode="raw"),
                                 dict(scene="go2",mode="rua")])
def test_bad_configuration_is_rejected(client,req):
    with pytest.raises(WebSocketDisconnect) as err:
        with client.websocket_connect(WS) as ws:
            ws.send_json(req)
            ws.receive_json()
    assert err.value.code==1008


def test_disallow_cross_origin(client):
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(WS,headers={"Origin":"https://outside.invalid"}):pass


def test_bad_input_rejected(client):
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(WS) as ws:
            ws.send_json(dict(scene="arm"))
            ws.receive_json()
            ws.send_json(dict(op="keys",value=["w","other"]))
            ws.receive_json()
    for request in (dict(op="tape",track="../"),dict(op="move",keys=["z"],speed=6,grip=-1),
                    dict(op="move",keys=["long"],grip=-1),dict(op="reset",frame=81)):
        with pytest.raises(ValueError):hand_command(request)


def test_video_range_and_counterfactual_prefix(client):
    rows=client.get("/forkdata/index.json").json()
    measures=client.get("/forkdata/measures.json").json()
    assert len(rows)==len(measures)==8
    for row in rows:
        assert row["original_match"] and row["repeat_checked"]
        seed=row["seed"]
        data={}
        for k,v in row["variants"].items():
            path=FORK/str(seed)/k
            info=json.loads(path.with_suffix(".json").read_text())
            assert info["success"]==v["success"] and info["steps"]==v["steps"]<=220
            data[k]=[x["signature"] for x in info["rows"]]
            assert len(data[k])==info["steps"]+1
            res=client.get(f"/forkdata/{seed}/{k}.mp4",headers={"Range":"bytes=0-15"})
            assert res.status_code==206 and len(res.content)==16 and b"ftyp" in res.content
        for key,signatures in data.items():
            assert signatures[:81]==data["direct"][:81]
            if key!="direct":assert signatures[:86]==data["hold"][:86]
        vote=measures[str(seed)]["votes"]
        assert vote["P0"]["path"]==vote["P3"]["path"]
        for result in vote.values():
            assert row["variants"][result["path"]]["success"]==result["success"]


def test_transfer_report_consistency(client):
    result=client.get("/api/transfer").json()
    data=client.get("/api/transfer/records")
    assert hashlib.sha256(data.content).hexdigest()==result["records_sha"]
    rows=data.json()
    assert len(rows)==result["pairs"]
    for r in rows:
        assert r["take"]["age"]==r["wait"]["age"]==r["age"]
        assert r["wait"]["frame"]-r["take"]["frame"]==21
    threshold=result["policies"]["source"]["threshold"]
    chosen=[r["wait" if r["age"]>=threshold else "take"] for r in rows if r["group"]=="test"]
    assert sum(v["ok"] for v in chosen)==result["experiments"]["test"]["source"]["ok"]
