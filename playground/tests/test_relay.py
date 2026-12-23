"""Two free bases, two learned walkers, one physical door and a shared 25 Hz clock."""
from hashlib import sha256
import numpy as np
import mujoco as mj
import pytest
from fastapi.testclient import TestClient

from playground import relay,relay_study
from playground.server import app,new_trial
from playground.paired import Paired

BASE="http://127.0.0.1:7861"


def test_double_support_recovery_and_rewind():
    timeline,info=new_trial(dict(scene="g1",challenge="relay-slip",mode="source",seed=0))
    assert info["geometry"]=="relay"
    w=timeline.world
    assert sum(w.m.jnt_type==mj.mjtJoint.mjJNT_FREE)==2
    assert w.m.nu==36 and w.plate_drop<.001 and w.lift<.001
    past={}
    while not w.terminal:
        timeline.advance()
        assert not w.fallen and w.hits==0
        if w.frame in (72,125,182,204,262,369):
            past[w.frame]=w.d.qpos.copy(),w.packet()["relay"]
        if w.frame==72:
            assert w.on_pad and w.lift>1.8 and w.pressure>0.
        if w.frame==125:assert not w.on_pad and w.lift<1.
        if w.frame==182:assert w.restored==1 and w.on_pad and w.clearance
    assert w.terminal=="success" and w.passed<w.latch<w.frame
    assert w.button_max>=.009 and w.arm_touch and w.settle>=6 and w.beam_frames>0
    assert np.isclose(w.d.time,.04*w.frame)
    for frame,(q,r) in reversed(past.items()):
        restored=timeline.rewind(frame)
        np.testing.assert_array_equal(restored.d.qpos,q)
        assert restored.packet()["relay"]==r
    timeline.control("switch")
    assert timeline.world.mode=="manual" and timeline.world.pilot=="g1"
    timeline.control("keys",["w"])
    timeline.advance()
    timeline.control("switch")
    assert timeline.world.pilot=="go2" and not timeline.world.keys
    timeline.control("auto")
    assert timeline.world.mode=="source"


def test_delayed_signal_changes_only_after_its_arrival():
    p=Paired({"pair":"signal"},new_trial)
    while p.frame<179:p.advance()
    a,b=p.packet()["sides"]
    assert a["pose"]==b["pose"] and a["relay"]["sent"]==129
    p.advance()
    a,b=p.packet()["sides"]
    assert a["relay"]["sync"] and not a["relay"]["rejected"]
    assert b["relay"]["age"]==50 and b["relay"]["rejected"] and not b["relay"]["sync"]
    while not p.terminal:p.advance()
    assert [s["result"] for s in p.packet()["sides"]]==["miss","success"]
    p.rewind(45)
    p.control("release")
    assert all(s["relay"]["waiting"]==58 for s in p.packet()["sides"])


def test_proofs_and_wiring():
    with TestClient(app,base_url=BASE,headers={"Origin":BASE}) as c:
        info=c.get("/api/index").json()
        assert {"dash","signal","handover"}<=info["pair"].keys()
        assert sha256(c.get("/pack/relay").content).hexdigest().startswith(info["relay"]["sha"])
        d=c.get("/api/relay-study").json()
        assert len(d["rows"])==640 and d["source"]==relay_study.stamp()
        assert d["counts"]==relay_study.summary(d["rows"]) and d["threshold"]==4
        assert d["counts"]["relay-lag/source"]["wait"]==32
        with c.websocket_connect("ws://127.0.0.1:7861/live") as ws:
            ws.send_json(dict(scene="g1",challenge="relay",mode="source"))
            assert ws.receive_json()["type"]=="ready"
            for op in ("delay","release","switch"):
                ws.send_json(dict(op=op))
                state=ws.receive_json()["state"]
            assert state["relay"]["pilot"]=="g1" and state["relay"]["waiting"]==58
    for method in ("flash","target","coach"):
        with pytest.raises(ValueError):relay.Relay(0,method,"relay")
