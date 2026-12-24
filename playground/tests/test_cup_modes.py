"""Check prediction ablations through the public Studio websocket."""
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from playground.server import app, new_trial

BASE = "http://127.0.0.1:7861"
LIVE = "ws://127.0.0.1:7861/live"
SETUP = dict(scene="home", challenge="shift", seed=447, mode="coach")
CUE = dict(frame=72, question="cup")


def test_prediction_switch_is_local_to_cup_practice():
    for bad in (dict(prediction="hidden"), dict(prediction=True), dict(mode="flash", prediction="off"),
                dict(scene="piano", prediction="off")):
        with pytest.raises(ValueError, match="prediction mode"):
            new_trial({**SETUP, **bad})
    with patch("playground.server.attach", side_effect=AssertionError("predictor loaded")):
        tl, info = new_trial(dict(SETUP, prediction="off"))
        assert tl.world.monitor is None and info["prediction"] == "off"
    with patch("playground.server.attach", side_effect=lambda w: w):
        tl, info = new_trial(dict(SETUP, prediction="control"))
        assert not tl.world.use_prediction and info["prediction"] == "off"


def test_same_choice_and_motion_with_or_without_prediction():
    physical = {}
    peaks = {}
    with TestClient(app, base_url=BASE, headers={"Origin": BASE}) as client:
        for mode in ("off", "monitor", "control"):
            with client.websocket_connect(LIVE) as ws:
                def request(op, **kw):
                    ws.send_json(dict(op=op, **kw))
                    return ws.receive_json()

                ws.send_json(dict(SETUP, prediction=mode))
                start = ws.receive_json()
                assert start["type"] == "ready" and start["info"]["prediction"] == mode
                history = [start["state"]]
                for _ in range(72):
                    msg = request("step")
                    history.append(msg["state"])
                assert msg["paused"] and [s["f"] for s in history] == list(range(73))
                q = history[-1]["question"]
                assert (q["id"], q["frame"], q["estimate_age"], q["capture_age"]) == ("cup", 72, 21, [51, 27])
                assert list(q["choices"])[:2] == ["reuse", "inspect"]
                for view, age in zip(q["wrist"], q["capture_age"], strict=True):
                    captured = history[q["frame"] - age]["optic"]
                    assert view == {"size": captured["size"], "rgb": captured["rgb"]}
                token = request("bookmark")["save"]["token"]
                if mode == "control":
                    assert q["advice"]["matched"] and "rule" in q["choices"]
                    assert "17.52" in q["info"]
                else:
                    assert "advice" not in q and len(q["choices"]) == 2
                    assert all("forecast" not in s for s in history)
                    assert request("inquire", **CUE)["type"] == "warning"
                    for blocked in ("model", "cache", "rule"):
                        assert request("answer", **CUE, value=blocked)["type"] == "warning"
                answer = request("answer", **CUE, value="inspect")["state"]
                assert answer["answers"][-1]["choice"] == "inspect"
                if mode == "off":
                    assert "forecast" not in answer
                else:
                    peaks[mode] = max(answer["forecast"]["raw_recent"][-19:])
                stepped = ws.receive_json()["state"]
                assert stepped["f"] == 73 and stepped["checksExtra"] == 1
                physical[mode] = [(s["pose"], s["optic"], s["gap"]) for s in [*history, stepped]]
            with client.websocket_connect(LIVE) as resumed:
                resumed.send_json(dict(scene="home", resume=token))
                restored = resumed.receive_json()
                assert restored["resumed"] and restored["oldest"] == 72
                assert restored["info"]["prediction"] == mode
                assert restored["state"]["question"] == q
                assert ("forecast" in restored["state"]) == (mode == "control")
    assert physical["off"] == physical["monitor"] == physical["control"]
    assert peaks["monitor"] == peaks["control"] > 17
