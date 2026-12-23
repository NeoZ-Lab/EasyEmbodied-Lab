"""Full-body navigation and uninterrupted kitchen manipulation."""
import json
import numpy as np
import pytest
import mujoco as mj
from fastapi.testclient import TestClient
from hashlib import sha256

from playground import kitchen, kitchen_study
from playground.server import app,new_trial,wire

BASE="http://127.0.0.1:7861"
WS="ws://127.0.0.1:7861/live"


def test_rig_has_no_attachment_or_door_motor():
    w=kitchen.Kitchen()
    m=w.m
    assert m.neq==0 and m.nu==27
    assert m.jnt_type[0]==mj.mjtJoint.mjJNT_FREE and m.joint("mug").type[0]==mj.mjtJoint.mjJNT_FREE
    assert m.actuator_trnid[:,0].max()<m.joint("slide_shut").id<m.joint("mug").id
    assert w.robot.site==m.site("pinch").id
    assert w.walker.net.h.shape==(64,)
    assert len(w.d.qpos)==42 and len(w.d.qvel)==40
    for i in range(5):
        v=kitchen.Kitchen(i,challenge="kitchen-shift")
        assert np.linalg.norm(kitchen.probe(m,v.d)[0]-v.initial)<.003
        assert abs(kitchen.probe(m,v.d,True)[0][1]-kitchen.KNOB[1])<.003


def test_end_to_end_then_replay_without_teleportation():
    tl,info=new_trial(dict(scene="g1",challenge="kitchen-return",mode="flash"))
    assert info["geometry"]=="kitchen" and info["proposal"]["id"]=="protect_progress"
    w=tl.world
    ref={}
    while not w.terminal:
        tl.advance()
        assert not w.fallen
        if w.frame in (304,320,704,721,911):
            ref[w.frame]=w.d.qpos.copy()
            assert json.loads(wire(w.packet()))["kitchen"]["stage"]==w.stage
        if w.frame==350:
            assert w.held and w.cup[2]>kitchen.STOCK[2]+.043
        if w.frame==721:
            assert w.placed() and w.closure<kitchen.CLOSED and w.retries==1
    assert w.terminal=="success" and w.completed()
    assert w.at_handle>12 and w.grasp_frames>80 and w.retries==1 and w.regrips==0
    assert w.door_losses==1 and w.violations==0
    assert np.isclose(w.d.time,w.frame*.04)
    assert np.linalg.norm(w.d.qpos[:2])<1.13
    assert np.linalg.norm(ref[704][w.mug:w.mug+3]-w.cup)<.002
    for t in (721,704,320,304):
        restored=tl.rewind(t)
        np.testing.assert_array_equal(ref[t],restored.d.qpos)
    tl.control("grip")
    assert tl.world.mode=="manual"
    tl.advance()
    assert tl.world.d.qpos[32]<ref[304][32]
    tl.control("auto")
    assert tl.world.mode=="auto" and not tl.world.keys


def test_jammed_fingers_require_another_attempt():
    tl,info=new_trial(dict(scene="g1",mode="flash",challenge="kitchen-slip",seed=2))
    w=tl.world
    while not w.terminal:
        tl.advance()
        if w.frame==323:
            assert w.robot.blocked and not w.held
            assert min(w.d.qpos[32:34])>.05
        if w.frame==336:assert w.regrips==1 and w.stage=="retry"
    assert w.completed() and w.regrips==1 and w.retries==0


def test_all_decisions_and_skip_frames_can_be_reconstructed():
    with TestClient(app,base_url=BASE,headers={"Origin":BASE}) as c:
        info=c.get("/api/index").json()
        assert {"pinch","latch","cups"}<=info["pair"].keys()
        assert sha256(c.get("/pack/kitchen").content).hexdigest().startswith(info["kitchen"]["sha"])
        data=c.get("/api/kitchen-study").json()
        assert data["source"]==kitchen_study.stamp()
        assert len(data["rows"])==400 and data["counts"]==kitchen_study.summarize(data["rows"])
        with c.websocket_connect(WS) as ws:
            ws.send_json(dict(scene="g1",mode="manual",challenge="kitchen"))
            assert ws.receive_json()["type"]=="ready"
            ws.send_json(dict(op="kitchen_skip",value=304))
            frames=[]
            while True:
                batch=ws.receive_json()
                if batch["type"]=="landing":break
                assert batch["type"]=="burst"
                frames.extend(batch["records"])
            assert [r["f"] for r in frames]==list(range(1,273))
            assert batch["state"]["mode"]=="manual" and batch["paused"]
            ws.send_json(dict(op="rewind",value=256))
            packet=ws.receive_json()
            assert packet["state"]["pose"]==frames[255]["pose"]


def test_kitchen_disallows_unfamiliar_modes_and_invalid_layouts():
    for mode,seed in (("rua",0),("coach",0),("auto",True),("auto",-2),("flash",10000)):
        with pytest.raises(ValueError):new_trial(dict(scene="g1",mode=mode,challenge="kitchen",seed=seed))


def test_closed_door_occludes_cup_and_both_failures_recover():
    tl,info=new_trial(dict(scene="g1",challenge="kitchen-full",mode="flash"))
    w=tl.world
    assert w.closure>=kitchen.CLOSED
    assert kitchen.probe(w.m,w.d) is None
    assert kitchen.probe(w.m,w.d,True) is not None
    assert list(dict(info["bookmarks"]))==[332,500,532,586,755,917,1009]
    poses={}
    while not w.terminal:
        tl.advance()
        if w.frame==332:
            assert w.stage=="slide" and w.proposal is None and not w.entered
        if w.frame==455:
            assert w.entered and w.access<.028 and w.opening_contacts>10
            assert w.closure<.028 and not w.closed_once and w.door_losses==0
        if w.frame==535:assert w.robot.blocked and not w.held
        if w.frame==640:assert w.held and w.lift>.03
        if w.frame==1026:assert w.placed() and w.door_losses==1 and w.closure<.26
        if w.frame in (332,586,755,1009):poses[w.frame]=w.d.qpos.copy()
    assert w.terminal=="success" and w.frame==1449 and w.completed()
    assert w.retries==w.regrips==1 and w.violations==0 and w.door_losses==1
    assert abs(w.d.time-w.frame*.04)<1.e-6
    for t in reversed(poses):
        np.testing.assert_array_equal(poses[t],tl.rewind(t).d.qpos)
    assert tl.world.mode=="auto" and not tl.world.entered
    for _ in range(254):tl.advance()
    np.testing.assert_array_equal(poses[586],tl.world.d.qpos)
