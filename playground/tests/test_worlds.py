"""Physical outcomes, interventions and deterministic rollback on the user's server."""
import base64
import json
import numpy as np
import pytest
import mujoco as mj

from playground.catalog import create, SCENES
from playground.common import ASSETS, DT, POLICIES
from playground.evaluate import world_for
from playground.features import observation
from playground.legs import choose_lane
from playground.locomotion import G1LSTM
from playground.piano import arranged
from playground.predict import attach, model, limits
from playground.quadruped import velocity_actor
from playground.server import new_trial, wire
from playground.timeline import Timeline, Snapshot


def run(scene,challenge="normal",seed=0,policy="flash"):
    w=world_for(scene,challenge,policy,seed)
    while not w.terminal:
        w.advance()
        assert w.frame<=1700
    assert w.d.time==pytest.approx(DT*w.frame,abs=1e-7)
    assert w.packet()["result"]==w.terminal
    assert json.loads(wire(w.packet()))["f"]==w.frame
    return w


@pytest.mark.parametrize("scene",SCENES)
def test_export_and_causal_horizon(scene):
    net=model(scene)
    assert net.parity()<1.5e-4
    assert net.meta["holdout"]["rmse"]<net.meta["holdout"]["persist"]
    w=attach(create(scene))
    assert w.monitor.score is None
    for i in range(2+w.monitor.h):
        if i<w.monitor.h+2:assert w.monitor.score is None
        w.advance()
    assert w.monitor.score is not None
    assert w.monitor.last_start==2
    assert w.monitor.packet()["origin"]+w.monitor.h==w.frame
    assert np.isfinite(observation(w)).all()
    assert w.m.nbody==json.loads((ASSETS/"packs/index.json").read_text())[scene]["nb"]
    assert len(w.packet()["pose"])==7*(w.m.nbody-1)


@pytest.mark.parametrize(("k","ch","at","cmd"),[
    ("arm","layout",63,"disturb"),("home","routine",196,"tray"),("go2","late",87,"scan"),
    ("g1","resist",96,"bump"),("piano","pulse",94,"miss")])
def test_rollback_includes_controller_and_forces(k,ch,at,cmd):
    line,_=new_trial(dict(scene=k,seed=4,challenge=ch,mode="flash"))
    for i in range(at):
        if i==at-4:line.control(cmd)
        line.advance()
    pre=line.world
    snap=Snapshot(pre)
    state=pre.d.qpos.copy()
    restored=snap.restore()
    assert pre.m is restored.m and pre.d is not restored.d
    assert np.array_equal(pre.d.qpos,restored.d.qpos)
    for i in range(43):
        line.advance()
        restored.advance()
        assert np.array_equal(pre.d.qpos,restored.d.qpos)
    assert pre.packet()==restored.packet()
    line.rewind(at)
    assert line.revisions==1 and np.array_equal(line.world.d.qpos,state)
    for _ in range(43):line.advance()
    assert np.array_equal(line.world.d.qpos,restored.d.qpos)
    assert line.world.monitor.packet()==restored.monitor.packet()
    with pytest.raises(ValueError):line.rewind(line.world.frame+1)


def test_paired_sessions_share_no_active_state():
    t1,_=new_trial(dict(scene="go2"))
    t2,_=new_trial(dict(scene="go2"))
    t1.control("keys",["w"])
    for _ in range(37):
        t1.advance();t2.advance()
    assert t1.world.mode=="manual" and t2.world.mode=="auto"
    assert t1.world.keys=={"w"} and not t2.world.keys
    t1.rewind(16)
    assert not t1.world.keys and not t2.world.keys
    assert not np.shares_memory(t1.world.d.qpos,t2.world.d.qpos)


def test_kinematics_and_contact_success():
    w=run("arm","jam")
    assert w.terminal=="success" and w.attempts["drawer"]==2
    assert set(w.goal)=={"door","drawer","switch"}==w.touched
    assert w.stroke_samples[0]["seen"] and not w.stroke_samples[0]["physical"]
    assert all(a["passed"]==a["physical"] for a in w.stroke_samples)
    assert run("arm","jam",policy="direct").terminal=="miss"
    assert run("arm","layout",3).terminal=="success"


def test_detects_fixed_obstruction_without_counting_unfinished_work():
    w=run("arm","layout",212)
    assert w.terminal=="miss" and w.blocked=={"drawer"}
    assert w.attempts["drawer"]==1 and not w.passed("drawer")
    assert w.passed("door") and w.passed("switch")


def test_cup_estimator_contact_and_reevaluation():
    w=world_for("home","shift","flash",0)
    while not (w.current=="grasp" and w.phase_age==1):w.advance()
    assert w.optic["kind"]=="cup"
    assert len(base64.b64decode(w.optic["rgb"]))==47*47
    assert .000001<np.linalg.norm(w.cup[:2]-w.est[:2])<.004
    assert w.m.jnt_type[w.m.joint("cup_free").id]==mj.mjtJoint.mjJNT_FREE
    while not w.terminal:w.advance()
    assert w.terminal=="success" and w.grasped and w.lifted
    assert w.on_mat() and w.gap()<.049 and w.upright()>.971
    assert w.rescans==w.fine_checks==1 and w.skipped_checks==0
    assert w.m.neq<=1
    normal=run("home")
    assert normal.fine_checks==0 and normal.skipped_checks==1
    assert run("home","shift",policy="direct").terminal=="miss"


def test_preserves_cup_while_repairing_one_subgoal():
    w=run("home","routine",2)
    assert w.opened and w.terminal=="success"
    assert w.violations==1 and w.attempts["door"]==2 and w.attempts["verify"]==2
    assert all(w.attempts[k]==1 for k in ("open","find","grasp","place"))
    assert w.rescans==1 and w.on_mat()
    assert w.frame>600 and w.d.time>24.
    assert run("home","regress",policy="direct").terminal=="miss"


def test_translated_actors_match_source_networks():
    for name,fn in (("g1",G1LSTM()),("go2",velocity_actor())):
        with np.load(POLICIES/(name+".npz"),allow_pickle=False) as reference:
            result=np.stack([fn(x) for x in reference["x"]])
            assert np.max(abs(result-reference["y"]))<2.e-5


@pytest.mark.parametrize("k",("go2","g1"))
def test_same_turn_different_observation(k):
    a,b=(create(k,0,m,"normal") for m in ("auto","fixed"))
    assert a.m.jnt_type[0]==mj.mjtJoint.mjJNT_FREE
    while a.picked is None:
        assert np.array_equal(a.d.qpos,b.d.qpos)
        a.advance();b.advance()
    assert a.picked==b.picked and a.picked-a.scan_start==37
    assert a.view[1]==b.view[1]=="blocked"
    assert a.decision==-1 and b.decision==1
    for sim in (a,b):
        while not sim.terminal:sim.advance()
    assert a.arrived and not a.hits and not a.fallen and a.terminal=="success"
    assert b.terminal=="miss" and b.hits
    if k=="g1":assert a.pressed and a.peak>=.009


def test_g1_diagnoses_two_distinct_causes():
    stance=run("g1","offset")
    hand=run("g1","resist")
    assert stance.terminal==hand.terminal=="success"
    assert stance.realigns==1 and stance.hand_retries==0 and stance.diagnosis=="stance"
    assert hand.realigns==0 and hand.hand_retries==1 and hand.diagnosis=="hand"
    assert not hand.d.eq_active[hand.latch]
    assert run("g1","offset",policy="reach").terminal=="miss"


def test_frozen_navigation_probe_transfers():
    assert choose_lane(1,{})==1
    assert choose_lane(1,{1:"blocked"})==-1
    first=run("g1","far",7004)
    rescan=run("g1","far",7004,"source")
    assert first.probe_age==rescan.probe_age
    assert first.terminal=="miss" and rescan.terminal=="success"
    assert rescan.resampled and rescan.picked-first.picked==21
    assert rescan.hits<first.hits and not rescan.fallen


def test_physical_keys_onset_timing_and_rejoin():
    w=run("piano")
    assert w.player.keys.size==88 and w.m.jnt_type[0]==mj.mjtJoint.mjJNT_FREE
    assert w.terminal=="success" and not w.fall and w.worst<10.
    assert w.stats()["tp"]==59 and w.stats()["fp"]==0
    assert w.stats()["fn"]==1 and max(w.deltas)==80
    assert w.gaps and len(w.recover)==1 and len(w.stalled)==2
    assert run("piano","clean").stats()["f1"]==1.
    assert run("piano",policy="direct").hit==58
    retry=run("piano",policy="retry")
    assert retry.hit==59 and retry.actual==60
    bare=run("piano",policy="auto")
    assert bare.stats()["f1"]==w.stats()["f1"]


def test_chord_and_custom_score():
    w=create("piano",mode="manual")
    w.control("keys",["a","f","j"])
    for _ in range(4):w.advance()
    assert sorted(w.packet()["keys"])==[0,3,6]
    w.control("keys",[])
    for _ in range(7):w.advance()
    assert not any(w.active) and w.actual==3
    a={"columns":[0b10011,0,128,0]*4,"step":6}
    line,info=new_trial(dict(scene="piano",challenge="custom",phrase=a))
    assert len(info["music"]["score"])==16
    while not line.world.terminal:line.advance()
    assert line.world.stats()["tp"]==16 and not line.world.fall
    for phrase in [None,{},dict(step=3,columns=[1]*16),dict(step=8,columns=[True]*16),
                   dict(step=8,columns=[1024]*16),dict(step=6,columns=[0]*16)]:
        with pytest.raises(ValueError):arranged(phrase)
