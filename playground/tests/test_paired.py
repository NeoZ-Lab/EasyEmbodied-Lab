"""Cross-mode and handoff regression tests. Use one websocket per comparison."""
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from playground.server import app, new_trial
from playground.paired import Paired, SETS

BASE="http://127.0.0.1:7861"
WS="ws://127.0.0.1:7861/pair"


@pytest.mark.parametrize("case",SETS)
def test_equal_physics_and_initial_observations(case):
    pair=Paired({"pair":case},new_trial)
    first=pair.packet()
    a,b=first["sides"]
    assert a["f"]==b["f"]==0 and a["pose"]==b["pose"]
    assert a["metrics"]==b["metrics"]
    assert len(pair.initial)==64
    for _ in range(3):pair.advance()
    assert pair.frame==3 and not pair.terminal
    assert pair.details()["initial"]==pair.initial
    assert all(s["f"]==3 for s in pair.packet()["sides"])


def test_constant_clock_after_early_exit_and_restore():
    pair=Paired({"pair":"turn"},new_trial)
    for _ in range(105):pair.advance()
    before=pair.packet()
    assert {s["decision"] for s in before["sides"]}=={-1,1}
    while not pair.terminal:
        pair.advance()
        assert pair.frame<690
    a,b=pair.packet()["sides"]
    assert a["f"]<b["f"] and (a["result"],b["result"])==("miss","success")
    pair.rewind(a["f"]+1)
    assert pair.timelines[0].world.terminal=="miss"
    assert not pair.terminal
    pair.rewind(105)
    assert not pair.terminal
    assert [s["pose"] for s in before["sides"]]==[s["pose"] for s in pair.packet()["sides"]]
    pair.control("bump")
    assert pair.interventions==[[105,"bump"]]
    for _ in range(10):pair.advance()
    post=pair.packet()
    pair.rewind(111)
    for _ in range(4):pair.advance()
    for a,b in zip(pair.packet()["sides"],post["sides"]):
        assert a["pose"]==b["pose"] and a["forecast"]==b["forecast"]
    pair.rewind(105)
    assert not pair.interventions


def test_unsupported_controls_and_cases():
    with pytest.raises(ValueError):Paired({"pair":"unknown"},new_trial)
    p=Paired({"pair":"keys"},new_trial)
    for command in ("press","manual","bump","keys"):
        with pytest.raises(ValueError):p.control(command)
    for side,frame in [(0,1),(1,-1),(-1,0),(True,0)]:
        with pytest.raises(ValueError):p.select(side,frame)


@pytest.fixture(scope="module")
def client():
    with TestClient(app,base_url=BASE,headers={"Origin":BASE}) as c:yield c


@pytest.mark.parametrize("case,stimulus,side",[
    ("turn","bump",1),("keys","lag",0),("steps","lock",1),("cabinet","tray",0),("spring","disturb",1)])
def test_paired_ws_retains_state_and_input_history(client,case,stimulus,side):
    with client.websocket_connect(WS) as ws:
        ws.send_json(dict(pair=case))
        first=ws.receive_json()
        assert first["type"]=="ready" and first["info"]["pair"]==case

        def send(op,value=None):
            ws.send_json(dict(op=op,value=value))
            return ws.receive_json()
        for _ in range(26):send("step")
        assert send(stimulus)["state"]["n"]==1
        states=[send("step")["state"] for _ in range(8)]
        a=send("rewind",30)
        assert a["type"]=="branch" and a["state"]["n"]==1
        assert a["state"]["sides"][side]["pose"]==states[3]["sides"][side]["pose"]
        for _ in range(2):send("step")
        ws.send_json(dict(op="select",side=side,frame=30))
        assert ws.receive_json()==dict(type="selected",frame=30)
        ws.send_json(dict(op="join"))
        live=ws.receive_json()
        assert live["type"]=="ready" and live["paused"] and live["state"]["f"]==30
        assert live["info"]["policy"]==SETS[case][3+side]
        nxt=send("step")["state"]
        assert nxt["pose"]==states[4]["sides"][side]["pose"]
        assert nxt["forecast"]==states[4]["sides"][side]["forecast"]
        assert send("manual")["state"]["mode"]=="manual"
        assert send("rewind",20)["state"]["f"]==20


def test_only_same_origin_and_confirmed_pick(client):
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(WS,headers={"Origin":"https://unrelated.invalid"}):pass
    with pytest.raises(WebSocketDisconnect) as err:
        with client.websocket_connect(WS) as ws:
            ws.send_json(dict(pair="turn"))
            ws.receive_json()
            ws.send_json(dict(op="select",side=1,frame=0))
            ws.receive_json()
            ws.send_json(dict(op="play"))
            ws.receive_json()
    assert err.value.code==1008
