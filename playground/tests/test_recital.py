"""Arm transfer, score assignment, physical key edges and browser-facing payloads."""
from itertools import chain

import mujoco as mj
import numpy as np
import pytest
from fastapi.testclient import TestClient

from playground import recital_study
from playground.fingering import GROUPS,SPLIT,compile_score,score_input,piece,travel
from playground.key_reach import HOME,span
from playground.server import app,new_trial


def test_complete_range_and_valid_chords():
    keys=[set(chain.from_iterable(span(side,g) for g in groups))-{None} for side,groups in enumerate(GROUPS)]
    assert keys==[set(range(40,64)),set(range(64,89))]
    for task in ("spectrum","nocturne","crossfade"):
        _,_,target=piece(task)
        notes,actions=compile_score(target)
        assert len(notes)==len(target)
        hands=[HOME,HOME]
        end=[0,0]
        q=0
        for (t,i,d),note in zip(notes,target):
            while q<len(actions) and actions[q][0]<=t:
                frame,side,pose=actions[q]
                assert frame>end[side]
                end[side]=frame+travel(side,hands[side],pose)
                hands[side]=pose
                q+=1
            side=int(note[1]>SPLIT)
            assert side==i//5 and t>=end[side]+3
            assert span(side,hands[side])[i%5]==note[1]


def test_fingering_refuses_to_invent_sounds():
    data=dict(step=8,ticks=[[0,45,8],[0,43,9],[0,44,8],[2,108,3],[16,21,9]])
    _,_,raw=score_input(data)
    notes,_=compile_score(raw)
    # Mix of white and black chords on one hand, two extreme keys out of reach.
    assert sum(i>=0 for t,i,d in notes)==2 and len(raw)==5
    tl,info=new_trial(dict(scene="piano",mode="flash",challenge="midi",score=data))
    assert info["music"]["skipped"]==3
    while not tl.world.terminal:tl.advance()
    assert tl.world.stats()["fn"]>=3 and tl.world.terminal=="miss"
    assert tl.world.actual==len(tl.world.onsets)


def test_score_bounds():
    for ticks in ([],None,[[]],[[False,50,1]],[[0,41,0]],[[0,21,111]],[[1661,27,4]],
                  [[0,45,5],[0,45,2]],[[0,20,4]],[[0,109,1]],[[i,70,4] for i in range(221)]):
        with pytest.raises(ValueError):score_input(dict(step=6,ticks=ticks))
    with pytest.raises(ValueError):score_input(dict(step=6,ticks=[[0,72,8]],extra=True))


def test_spectrum_plays_every_white_and_black_note_and_rewinds():
    tl,info=new_trial(dict(scene="piano",challenge="spectrum",mode="flash"))
    w=tl.world
    assert info["music"]["moving"] and w.m.neq==0
    assert w.m.jnt_type[0]==mj.mjtJoint.mjJNT_FREE
    assert w.m.actuator_trnid[:,0].max()<w.m.joint("note21").id
    states=[]
    while not w.terminal:
        tl.advance()
        if w.frame==202:
            assert any(w.inflight)
            states=[w.d.qpos.copy()]
        if w.frame==224:states.append(w.d.qpos.copy())
    assert sorted(n for t,n in w.onsets)==list(range(40,89))
    assert w.stats()["f1"]==1 and w.worst<3 and w.transitions==[6,6]
    assert w.black_hits==20
    pos=tl.rewind(202)
    np.testing.assert_array_equal(pos.d.qpos,states[0])
    while pos.frame<224:tl.advance()
    np.testing.assert_array_equal(pos.d.qpos,states[1])


def test_keyboard_movement_uses_explicit_private_hands():
    tl,_=new_trial(dict(scene="piano",challenge="nocturne",mode="manual"))
    with pytest.raises(ValueError):tl.control("position",[1,12,False])
    with pytest.raises(ValueError):tl.control("position",[1,0,1])
    tl.control("position",[0,0,True])
    for _ in range(32):tl.advance()
    assert tl.world.mapping[:5]==(49,51,None,54,56)
    tl.control("keys",["a","d","h"])
    for _ in range(5):tl.advance()
    assert {n for t,n in tl.world.onsets}=={49,72}
    assert tl.world.inflight==[None,None]
    assert tl.world.black_hits==1
    assert tl.world.state()["registers"]["active"]==[49,72]


def test_release_evidence_and_score_api():
    origin="http://127.0.0.1:7861"
    with TestClient(app,base_url=origin,headers={"Origin":origin}) as c:
        config=c.get("/api/index").json()
        assert config["recital"] and config["recital_study"]
        data=c.get("/api/recital-study").json()
        assert len(data["rows"])==52 and data["source"]==recital_study.stamp()
        assert data["counts"]==recital_study.summarize(data["rows"])
        assert len({str(r["jams"]) for r in data["rows"] if r["task"]=="crossfade"})==16
        with c.websocket_connect("ws://127.0.0.1:7861/live") as s:
            s.send_json(dict(scene="piano",challenge="midi",mode="manual",score=dict(step=6,ticks=[[0,49,7]])))
            ready=s.receive_json()
            assert ready["info"]["music"]["pitches"]==[[32,49,7]]
            s.send_json(dict(op="position",value=[1,3,True]))
            assert s.receive_json()["state"]["registers"]["wanted"][1]==[3,True]
