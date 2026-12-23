"""Regressions in already completed household goals. Check physical contact after the fault."""
import json
import numpy as np
import pytest
from fastapi.testclient import TestClient

from playground import restore,righting,restore_study,righting_study
from playground.server import app,new_trial
from playground.practice import question
from playground.timeline import Snapshot


@pytest.fixture(scope="module")
def start():
    tl,_=new_trial(dict(scene="g1",mode="coach",challenge="kitchen-restore",seed=0))
    while tl.world.stage!="check" and not tl.world.terminal:tl.advance()
    w=tl.world
    assert w.frame==932 and w.entered and w.placed() and w.closed_once
    assert w.first_drop<w.first_close<=w.frame
    return Snapshot(w)


@pytest.mark.parametrize("case,expected",[
    ("slide",["replace","leave"]),("door",["door","leave"]),
    ("both",["replace","door","leave"]),("graze",["leave"]),("quiet",["leave"]),("tip",["leave"])])
def test_minimum_scope(start,case,expected):
    w=start.restore()
    w.setup_fault(case)
    for _ in range(17):w.advance()
    assert w.frame==949
    q=question(w)
    assert q["id"]=="exit" and q["reading"]==w.cam
    assert ("replace" in q["choices"])==(case!="tip")
    assert w.placed_once and w.first_close<=932
    if case=="slide":
        assert w.cam["error"]>restore.LIMIT and abs(w.cam["error"]-w.miss)<.002
    while not w.terminal:w.advance()
    assert w.decisions==expected
    assert (w.terminal=="success")==(case!="tip")
    assert not w.fallen and w.safety_stop==(case=="tip")
    assert w.recups==int("replace" in expected)
    assert w.retries==int("door" in expected)
    if w.recups:
        assert w.contacts_after>10 and w.offset and w.peak_after>.01 and w.miss<.012
        if not w.retries:assert not w.door_losses


def test_tilted_rim_decision_restores_exact_physics():
    tl,info=new_trial(dict(scene="g1",seed=0,challenge=righting.TASK,mode="coach"))
    assert info["geometry"]=="kitchen" and (949,"做判断") in info["bookmarks"]
    while not question(tl.world) and not tl.world.terminal:tl.advance()
    q=question(tl.world)
    assert q["id"]=="upright" and q["frame"]==949 and q["rim"]["can"]
    assert tl.world.d.xmat[tl.world.cup_id,8]<.3 and not tl.world.placed()
    state=tl.world.d.qpos.copy()
    def answer(which):tl.control("_answer",dict(id="upright",frame=949,choice=which))
    answer("direct")
    while not tl.world.terminal:tl.advance()
    assert tl.world.struck and not tl.world.fallen and tl.world.terminal=="miss"
    tl.rewind(949)
    assert question(tl.world)==q
    np.testing.assert_array_equal(tl.world.d.qpos,state)
    answer("clearance")
    while tl.world.frame<1400:tl.advance()
    midway=Snapshot(tl.world)
    assert tl.world.held and tl.world.up_mm>120 and tl.world.closure<.05
    w=midway.restore()
    for _ in range(28):tl.advance();w.advance()
    np.testing.assert_array_equal(w.d.qpos,tl.world.d.qpos)
    while not tl.world.terminal:tl.advance()
    w=tl.world
    assert w.terminal=="success" and w.frame==2008
    assert w.n_turn>=60 and w.righted and w.open_again>1 and w.closed_after>1
    assert w.miss<.01 and w.d.xmat[w.cup_id,8]>.968
    assert w.closure>=restore.CLOSED and w.placed() and w.standing and not w.struck


def test_reports_keep_old_failures_and_reuse_real_split():
    d=json.loads(restore_study.DEST.read_text())
    e=json.loads(righting_study.DEST.read_text())
    assert d["source"]==restore_study.stamp()
    assert e["source"]==righting_study.stamp()
    assert d["counts"]==restore_study.summarize(d["rows"])
    assert e["counts"]==righting_study.summary(e["rows"],d["rows"])
    assert len(d["rows"])==1200 and len(e["rows"])==320
    assert d["counts"]["tip"]["flash"]["ok"]==0
    assert d["counts"]["all"]["flash"]["ok"]==d["counts"]["all"]["always"]["ok"]==200
    assert d["counts"]["all"]["aim"]["ok"]==196
    for group in ("previous","new"):
        summary=e["counts"][group]
        assert summary["clearance"]["ok"]==summary["blind"]["ok"]==40
        assert summary["direct"]["hit"]==40 and summary["direct"]["ok"]==0


def test_web_routes():
    base="http://127.0.0.1:7861"
    with TestClient(app,base_url=base,headers={"Origin":base}) as c:
        info=c.get("/api/index").json()
        assert info["righting"] and info["restore"] and {"right","restore"}<=set(info["pair"])
        assert len(c.get("/api/upright-study").json()["rows"])==320
        assert len(c.get("/api/restore-study").json()["rows"])==1200
