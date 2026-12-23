"""Practice pauses, interventions, and two-stage model decision protocols."""

import pytest
from fastapi.testclient import TestClient
from playground.advisor import choose_device, data_env
from playground.practice import question,try_options
from playground.server import app,new_trial
from playground.timeline import Snapshot
from playground.cup_policy import key

BASE="http://127.0.0.1:7861"
LIVE="ws://127.0.0.1:7861/live"


@pytest.mark.parametrize("scene,challenge,answers,frames",[
    ("arm","jam",["check"],[99]),("home","routine",["rule","repair"],[186,516]),
    ("piano","normal",["window","window"],[96,224]),("g1","offset",["feet"],[129]),
    ("go2","normal",["right"],[90]),("g1","far",["look"],[92])])
def test_cues_are_repeatable_and_reversible(scene,challenge,answers,frames):
    tl,_=new_trial(dict(scene=scene,challenge=challenge,mode="coach",seed=7004 if challenge=="far" else 0))
    expected=[]
    for a,f in zip(answers,frames):
        while not tl.world.terminal and not question(tl.world):tl.advance()
        q=question(tl.world)
        assert q and tl.world.frame==q["frame"]==f
        assert a in q["choices"]
        v=dict(frame=f,id=q["id"],choice=a)
        tl.control("_answer",v)
        for _ in range(6):tl.advance()
        state=tl.world.packet()
        tl.rewind(f+3)
        assert tl.world.answers[-1]["choice"]==a
        for _ in range(3):tl.advance()
        after=tl.world.packet()
        assert state["pose"]==after["pose"] and state["forecast"]==after["forecast"]
        tl.rewind(f)
        assert question(tl.world)==q
        tl.control("_answer",v)
        expected.append(a)
    while not tl.world.terminal:tl.advance()
    assert tl.world.terminal=="success"
    assert [i["choice"] for i in tl.world.answers]==expected


def test_counterfactual_does_not_change_real_state_even_when_the_model_is_wrong():
    tl,_=new_trial(dict(scene="home",mode="coach",challenge="shift",seed=447))
    while not question(tl.world):tl.advance()
    w=tl.world
    q=question(w)
    assert q["advice"]["matched"] and q["advice"]["tool"]=="reuse"
    before=Snapshot(w)
    verdicts=try_options(before)
    assert not verdicts["reuse"]["ok"]
    assert verdicts["inspect"]["ok"] and verdicts["rule"]["ok"]
    assert question(w)==q and not w.answers
    assert Snapshot(w).state.tobytes()==before.state.tobytes()


def test_inquiry_is_bounded_and_environment_is_sanitized(monkeypatch):
    assert choose_device("0, 20479, 11\n1, 1297, 0\n") is None
    assert choose_device("0, 30977, 98\n2, 45227, 25\n3, 53090, 29") == 3
    monkeypatch.setenv("EASYEMBODIED_FLASH_API_KEY","no-external-model")
    monkeypatch.setenv("HF_TOKEN","no-remote-model")
    env=data_env(3)
    assert "EASYEMBODIED_FLASH_API_KEY" not in env and "HF_TOKEN" not in env
    assert env["CUDA_VISIBLE_DEVICES"]=="3"
    assert env["HF_HUB_OFFLINE"]=="1"


def test_advice_ws_only_accepts_frozen_server_evidence(monkeypatch):
    received=[]
    async def fake_inquire(e):
        received.append(e)
        return dict(status="ok",digest=key(e),tool="fallback",normal="reuse",reverse="inspect",
                    ms=47,peak_mib=0,runs=[{},{}])
    monkeypatch.setattr("playground.server.advisor.run",fake_inquire)
    with TestClient(app,base_url=BASE,headers={"Origin":BASE}) as c, c.websocket_connect(LIVE) as ws:
        ws.send_json(dict(scene="home",challenge="shift",seed=447,mode="coach"))
        assert ws.receive_json()["type"]=="ready"
        def req(op,**more):
            ws.send_json(dict(op=op,**more))
            return ws.receive_json()
        assert req("inquire",frame=0,question="cup")["type"]=="warning"
        for _ in range(72):m=req("step")
        assert m["paused"] and m["state"]["question"]["id"]=="cup"
        assert req("play")["type"]=="warning"
        assert req("step")["type"]=="warning"
        assert req("answer",frame=71,question="cup",value="reuse")["type"]=="warning"
        cue=dict(frame=72,question="cup")
        reply=req("inquire",**cue,value={"digest":"spoofed","tool":"reuse"})
        assert reply["type"]=="practice" and reply["report"]["digest"]==m["state"]["question"]["advice"]["digest"]
        assert len(received)==1 and "tool" not in received[0]
        assert req("inquire",**cue)==reply
        assert len(received)==1
        x=req("answer",**cue,value="model")
        assert x["state"]["answers"][-1]["choice"]=="rule"
        assert x["state"]["answers"][-1]["source"]=="model"
        assert not x["paused"]
        applied=ws.receive_json()["state"]
        assert applied["f"]==73 and applied["checksExtra"]==1
        assert applied["advice"]["status"]=="ok"
