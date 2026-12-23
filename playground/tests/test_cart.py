"""Check passive dynamics, observation and paired docking controls."""
from hashlib import sha256
import json

import mujoco as mj
import numpy as np
import pytest
from fastapi.testclient import TestClient
from playground.cart import Delivery,GOAL
from playground.cart_study import stamp,summary
from playground.common import ASSETS
from playground.paired import Paired
from playground.server import app,new_trial,wire


def test_cart_is_free_and_passive():
    w=Delivery()
    assert w.m.nu==23
    assert w.m.joint("cart_base").type[0]==mj.mjtJoint.mjJNT_FREE
    assert all(n>=29 for n in w.axes) and len(w.axes)==4
    # G1 joints are the only motors. Neither the base nor the wheels can be actuated.
    assert w.m.actuator_trnid[:,0].max()<w.m.joint("cart_base").id
    assert np.all(w.d.qvel[w.axes]==0.)
    for _ in range(44):w.advance()
    assert w.counter==[0,0] and abs(w.base[0]-w.start_x)<.001
    while w.frame<95:w.advance()
    assert min(w.counter)>0 and w.both>0 and w.base[0]>1.9
    assert np.all(np.abs(w.d.qvel[w.axes])>1.)
    w.sense()
    assert abs(w.laser_x-w.base[0])<.001
    assert w.speed>.24


def test_controller_stops_on_missing_return():
    w=Delivery()
    w.base[1]=.39
    mj.mj_forward(w.m,w.d)
    w.advance()
    assert w.laser_x is None and w.finish_at==0 and w.current_cmd[0]<=0.
    assert not w.parked()


def test_trolley_controls_and_clock():
    pair=Paired({"pair":"dock"},new_trial)
    assert all(i["geometry"]=="cart" and i["proposal"] is None for i in pair.info)
    with pytest.raises(ValueError):pair.control("block_left")
    while pair.frame<107:pair.advance()
    past=pair.packet()["sides"]
    assert past[0]["pose"]==past[1]["pose"]
    while not pair.terminal:pair.advance()
    end=pair.packet()["sides"]
    assert (end[0]["result"],end[1]["result"])==("miss","success")
    assert end[1]["cart"]["stable"]>=12 and end[1]["cart"]["stop"]>end[0]["cart"]["stop"]
    assert abs(end[1]["cart"]["p"][0]-GOAL)<.025
    assert end[0]["standing"] and end[1]["standing"]
    assert json.loads(wire(end))==end
    pair.rewind(107)
    for before,after in zip(past,pair.packet()["sides"]):
        assert before["cart"]==after["cart"] and before["forecast"]==after["forecast"]
    pair.control("bump")
    pair.advance()
    tl,info=pair.select(1,107)
    tl.control("keys",["w"])
    tl.advance()
    assert info["geometry"]=="cart" and tl.world.mode=="manual"
    tl.control("press")
    assert not tl.world.do_extend
    tl.control("auto")
    assert not tl.world.keys and tl.world.mode=="auto"


def test_public_mjcf_and_study_integrity():
    addr="http://127.0.0.1:7861"
    with TestClient(app,base_url=addr,headers={"Origin":addr}) as c:
        data=c.get("/api/index").json()
        assert data["cart"] and data["cart_study"]
        assert data["pair"]["dock"]["controls"]=={"bump":"推一下 G1","lock":"增加阻力"}
        pack=c.get("/pack/cart")
        assert sha256(pack.content).hexdigest().startswith(data["cart"]["sha"])
        assert c.get("/pack/cart",headers={"If-None-Match":pack.headers["etag"]}).status_code==304
        report=c.get("/api/cart-study").json()
        assert report["source"]==stamp() and len(report["rows"])==360
        assert report["counts"]==summary(report["rows"])
        assert all((r["bimanual"]>0 and not r["fallen"]) for r in report["rows"])


@pytest.mark.parametrize("mode,seed",[("flash",0),("coach",1),("source",9),("auto",True),("auto",1.0),("auto",-1)])
def test_disallow_invalid_cart_modes_and_seeds(mode,seed):
    with pytest.raises(ValueError):new_trial(dict(scene="g1",challenge="cart",mode=mode,seed=seed))
