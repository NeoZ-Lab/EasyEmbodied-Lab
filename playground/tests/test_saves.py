"""Rejoin the same CPU simulation without adopting another tab's controls."""
import json

from fastapi.testclient import TestClient
import numpy as np
import pytest

from playground import saves
from playground.server import app,new_trial

BASE="http://127.0.0.1:7861"
WS="ws://127.0.0.1:7861/live"


def test_lifetime_capacity_and_bad_room():
    shelf=saves.Store(limit=2)
    t,meta=new_trial(dict(scene="arm"))
    old,kept=[shelf.save(t.world,meta,now=i)["token"] for i in range(2)]
    a=shelf.save(t.world,meta,now=2,automatic=True)["token"]
    b=shelf.save(t.world,meta,now=3,automatic=True)["token"]
    nxt=shelf.save(t.world,meta,now=4,automatic=True,previous=a)
    assert nxt["token"]==a and nxt["auto"] and nxt["seconds"]==saves.GRACE
    shelf.save(t.world,meta,now=5,automatic=True)
    assert not shelf.resume(b,"arm",now=6)
    assert shelf.resume(old,"arm",now=6)
    shelf.save(t.world,meta,now=7)
    assert shelf.resume(old,"arm",now=8) is None
    assert shelf.resume(kept,"g1",now=8) is None
    for invalid in ([],None,123,"","!"*32):
        assert shelf.resume(invalid,"arm",now=9) is None
    assert shelf.resume(a,"arm",now=saves.GRACE+3)
    assert shelf.resume(a,"arm",now=saves.GRACE+4) is None
    assert shelf.resume(kept,"arm",now=saves.LIFETIME)
    assert shelf.resume(kept,"arm",now=saves.LIFETIME+1) is None


@pytest.mark.parametrize("scene,challenge,mode,n",[
    ("arm","normal","flash",43),("home","shift","flash",64),
    ("go2","normal","flash",76),("g1","offset","flash",75),
    ("go2","hall","auto",67),("g1","relay-slip","source",184),
    ("g1","cart-drag","auto",89),("piano","normal","flash",42),
    ("piano","spectrum","flash",47),("g1","kitchen-full","flash",345)])
def test_resumed_rollout_stays_identical_and_separate(scene,challenge,mode,n):
    t,meta=new_trial(dict(scene=scene,seed=0,challenge=challenge,mode=mode))
    for _ in range(n):t.advance()
    shelf=saves.Store()
    slot=shelf.save(t.world,meta)
    a,_=shelf.resume(slot["token"],scene)
    assert a.earliest==n and a.world.poses()==t.world.poses()
    for _ in range(34):
        a.advance()
        t.advance()
    np.testing.assert_array_equal(a.world.d.qpos,t.world.d.qpos)
    np.testing.assert_array_equal(a.world.d.qvel,t.world.d.qvel)
    assert a.world.packet().get("forecast")==t.world.packet().get("forecast")
    b,info=shelf.resume(slot["token"],scene)
    assert b.world.frame==n and b.earliest==n and info["id"]==scene
    a.rewind(n)
    np.testing.assert_array_equal(a.world.d.qpos,b.world.d.qpos)
    assert b.revisions==0 and a.revisions==1


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setattr(saves,"store",saves.Store())
    with TestClient(app,base_url=BASE,headers={"Origin":BASE}) as c:
        yield c


def transact(ws,**kwargs):
    ws.send_json(kwargs)
    return ws.receive_json()


def test_rejoin_after_disconnect_does_not_stick_keys(client):
    assert client.get("/api/index").json()["saves"]
    with client.websocket_connect(WS) as ws:
        ready=transact(ws,scene="go2",mode="flash")
        assert not ready["resumed"]
        for _ in range(27):state=transact(ws,op="step")["state"]
        transact(ws,op="manual")
        transact(ws,op="keys",value=["w"])
        rescue=transact(ws,op="backup")
        assert rescue["type"]=="backup" and rescue["save"]["frame"]==27
        pinned=transact(ws,op="bookmark")
        assert pinned["paused"] and not pinned["save"]["auto"]
        ref=transact(ws,op="step")["state"]
    for slot in (pinned,rescue):
        token=slot["save"]["token"]
        assert saves.store.resume(token,"go2")[0].world.keys==set()
        with client.websocket_connect(WS) as ws:
            r=transact(ws,scene="go2",resume=token)
            assert token not in json.dumps(r)
            assert r["resumed"] and r["paused"] and r["oldest"]==27
            assert r["info"]==ready["info"] and r["state"]["pose"]==state["pose"]
            assert transact(ws,op="rewind",value=21)["type"]=="warning"
            assert transact(ws,op="step")["state"]["pose"]==ref["pose"]
    with client.websocket_connect(WS) as ws:
        assert transact(ws,scene="g1",resume=token)==dict(type="expired")


def test_resume_decision_without_replaying_model_call(client):
    with client.websocket_connect(WS) as ws:
        transact(ws,scene="g1",mode="coach",challenge="kitchen-watch",seed=3)
        ws.send_json(dict(op="kitchen_skip",value=546))
        while ws.receive_json()["type"]!="landing":pass
        before=transact(ws,op="bookmark")
    with client.websocket_connect(WS) as ws:
        after=transact(ws,scene="g1",resume=before["save"]["token"])
        assert after["state"]["question"]==before["state"]["question"]
        assert after["paused"] and after["oldest"]==546
        choice=transact(ws,op="answer",question="fingers",frame=546,value="align")
        assert choice["state"]["answers"][-1]["choice"]=="align"


def test_can_bookmark_after_paired_takeover(client):
    with client.websocket_connect("ws://127.0.0.1:7861/pair") as ws:
        transact(ws,pair="signal")
        for _ in range(4):transact(ws,op="step")
        assert transact(ws,op="select",side=1,frame=3)["type"]=="selected"
        joined=transact(ws,op="join")
        saved=transact(ws,op="bookmark")
    with client.websocket_connect(WS) as ws:
        r=transact(ws,scene="g1",resume=saved["save"]["token"])
        assert r["resumed"] and r["info"]==joined["info"]
        assert r["state"]["pose"]==joined["state"]["pose"]
