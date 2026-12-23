"""Counterfactual observations and live-advisor boundaries for the G1 cup task."""
from fastapi.testclient import TestClient
import pytest
from playground import finger_report
from playground.finger_policy import decide,fingerprint
from playground.practice import question,try_options
from playground.timeline import Snapshot
from playground.server import new_trial,app

BASE="http://127.0.0.1:7861"
WS="ws://127.0.0.1:7861/live"


def test_choice_snapshot_isolation_and_rewind():
    tl,info=new_trial(dict(scene="g1",challenge="kitchen-watch",mode="coach",seed=0))
    assert info["geometry"]=="kitchen" and info["proposal"]["id"]=="protect_progress"
    while not question(tl.world):tl.advance()
    w=tl.world
    q=question(w)
    assert q["frame"]==546 and q["recommendation"]=="hold"
    assert q["advice"] and len(q["views"])==2 and w.reading["ratio"]>1
    with pytest.raises(ValueError):w.advance()
    snap=Snapshot(w)
    results=try_options(snap)
    assert {k:v["ok"] for k,v in results.items()}==dict(lift=False,hold=True,align=True)
    assert question(w)==q and not w.selection and Snapshot(w).state.tobytes()==snap.state.tobytes()
    tl.control("_answer",dict(id="fingers",frame=546,choice="hold"))
    for _ in range(33):tl.advance()
    post=tl.world.packet()
    tl.rewind(555)
    for _ in range(24):tl.advance()
    assert tl.world.packet()["pose"]==post["pose"] and tl.world.selection=="hold"
    tl.rewind(546)
    assert question(tl.world)==q and not tl.world.selection
    tl.control("_answer",dict(id="fingers",frame=546,choice="align"))
    while not tl.world.terminal:tl.advance()
    assert tl.world.terminal=="success" and tl.world.regrips==1


def test_matches_inference_and_all_outcomes():
    j=finger_report.verify()
    assert j["calls"]==460 and len(j["rows"])==60
    assert j["counts"]["methods"]["raw"]["ok"]==36 and j["counts"]["order_changes"]==26
    r=next(row for row in j["rows"] if row["index"]==3)
    assert r["picked"]["flash"]=="align"
    assert set(r["evidence"])=={"schema","views","gap","offset","ratio","history"}
    assert decide(r["evidence"],"flash",None)==("align","uncached")
    assert all(x["picked"]["geometry"]==x["picked"]["flash"] for x in j["rows"])


def test_live_consensus_cannot_override_missing_contact(monkeypatch):
    calls=[]
    async def fake(record,*,fingers=False):
        assert fingers
        calls.append(fingerprint(record))
        return dict(status="ok",digest=calls[-1],normal="hold",reverse="hold",ms=10,peak_mib=0)
    monkeypatch.setattr("playground.server.advisor.run",fake)
    with TestClient(app,base_url=BASE,headers={"Origin":BASE}) as c:
        assert c.get("/api/finger-study").json()["counts"]["n"]==60
        with c.websocket_connect(WS) as ws:
            ws.send_json(dict(scene="g1",challenge="kitchen-watch",mode="coach",seed=3))
            assert ws.receive_json()["type"]=="ready"
            ws.send_json(dict(op="kitchen_skip",value=546))
            while True:
                m=ws.receive_json()
                if m["type"]=="landing":break
                assert m["type"]=="burst"
            assert m["paused"] and m["state"]["question"]["frame"]==546
            cue=dict(question="fingers",frame=546)
            ws.send_json(dict(op="inquire",value={"offset":0},**cue))
            r=ws.receive_json()
            assert len(calls)==1 and r["report"]["recommendation"]=="align"
            ws.send_json(dict(op="answer",value="live-choice",**cue))
            a=ws.receive_json()["state"]["answers"][-1]
            assert a["source"]=="live-choice" and a["choice"]=="align"
