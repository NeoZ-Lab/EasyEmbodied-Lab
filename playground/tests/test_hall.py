"""Shared locomotion maps, observation delays, editing and paired traces."""
from collections import deque
from hashlib import sha256
import numpy as np
import pytest
from fastapi.testclient import TestClient

from playground import hall, hall_study
from playground.server import app,new_trial


def shortest_distance(start,end,walls):
    q=deque([(start,0)])
    seen={start}
    while q:
        cell,dist=q.popleft()
        if cell==end:return dist
        for nxt in hall.neighbors(cell):
            if nxt in walls or nxt in seen:continue
            seen.add(nxt)
            q.append((nxt,dist+1))
    return -1


def test_minimum_length_paths_and_addressing():
    for i,p in enumerate(hall.CENTERS):
        assert hall.cell(p)==i
        for j in hall.neighbors(i):
            assert i in hall.neighbors(j)
            assert np.isclose(np.linalg.norm(hall.CENTERS[j]-p),hall.CELL)
    for seed in range(50):
        cells,goals,_=hall.generate(seed,"search")
        assert len(set(cells))==7
        blocked=set(cells)|{17}
        for goal in goals:
            path=hall.route(hall.START,goal,blocked)
            assert path[0]==hall.START and path[-1]==goal and set(path).isdisjoint(blocked)
            assert len(path)-1==shortest_distance(hall.START,goal,blocked)
            route=hall.bends(path)
            assert all(a%7==b%7 or a//7==b//7 for a,b in zip(route,route[1:]))


def test_map_validation_and_reachability():
    assert hall.custom([1,22,19,4])==([4,19,22],[1],0)
    for grid in (None, [],{}, "20.17",[20.],[True],[20,None],[35],[-1],[20,20],
                 [20,14],[20,15,7,21],[20,2,9,16,23,30],[20,3,3],list(range(16))):
        with pytest.raises(ValueError):hall.custom(grid)
    with pytest.raises(ValueError):hall.Hall("go2",challenge="search",grid=[20])
    w=hall.Hall("go2",challenge="studio")
    assert w.obstacle(7) and w.obstacle(15)
    assert not w.obstacle(21)
    assert not w.obstacle(20)
    w.control("target",15)
    assert w.goal==20
    assert set(w.state()["hall"]["cells"])=={7,15}
    assert w.memory=={7,15} and w.route[0]==21


@pytest.mark.parametrize("robot",["go2","g1"])
def test_observe_new_obstacle_and_rewind(robot):
    tl,info=new_trial(dict(scene=robot,challenge="studio",mode="auto",grid=[20]))
    w=tl.world
    assert info["geometry"]=="hall-"+robot
    while w.frame<8:tl.advance()
    tl.control("obstacle",17)
    w.look()
    assert 17 in w.true_cells and 17 not in w.memory and 17 not in w.scanned
    while 17 not in w.memory and not w.terminal and w.frame<230:tl.advance()
    assert w.replans>0 and 17 in w.memory and w.hits==0
    t=w.frame
    original=w.d.qpos.copy()
    assert w.ray[-1]
    while w.frame<t+15:tl.advance()
    tl.rewind(9)
    assert 17 in tl.world.true_cells and not tl.world.memory
    while tl.world.frame<t:tl.advance()
    assert np.array_equal(tl.world.d.qpos,original)
    assert 17 in tl.world.memory
    tl.rewind(8)
    assert 17 not in tl.world.true_cells
    tl.control("keys",["w"])
    assert tl.world.mode=="manual"
    tl.control("auto")
    assert tl.world.mode=="auto" and not tl.world.keys


@pytest.mark.parametrize("robot",["go2","g1"])
def test_search_uses_observed_marker_identity(robot):
    w=hall.Hall(robot,challenge="search")
    assert not w.observed and w.goal is None and w.aim in w.landmarks
    w.control("target",1)
    assert w.goal is None
    while not w.terminal:
        w.advance()
        if w.goal is not None:assert w.observed[w.goal]==w.color
    assert w.terminal=="success" and w.goal==w.marks[w.color]
    assert w.hits==0 and not w.fallen
    assert len(w.observed)>=2


def test_deployed_maps_and_reachable_editor():
    origin="http://127.0.0.1:7861"
    with TestClient(app,base_url=origin,headers={"Origin":origin}) as c:
        info=c.get("/api/index").json()
        assert info["hall_study"] and set(info["halls"])=={"hall-g1","hall-go2"}
        for key,manifest in info["halls"].items():
            assert sha256(c.get("/pack/"+key).content).hexdigest().startswith(manifest["sha"])
        data=c.get("/api/hall-study").json()
        assert data["source"]==hall_study.stamp()
        assert len(data["rows"])==240
        assert hall_study.summarize(data["rows"])==data["counts"]
        with c.websocket_connect("ws://127.0.0.1:7861/live") as ws:
            ws.send_json(dict(scene="go2",mode="auto",challenge="studio",grid=[20]))
            assert ws.receive_json()["state"]["hall"]["goal"]==20
            for op,value in [("obstacle",8),("target",1)]:
                ws.send_json(dict(op=op,value=value))
                state=ws.receive_json()["state"]["hall"]
                assert state["memory"]==state["cells"]==[8]
            assert state["goal"]==1
