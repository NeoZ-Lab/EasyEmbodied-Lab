"""Cross-mechanism study uses held-out evidence and replayable, bounded decisions."""
import json
import pytest
from fastapi.testclient import TestClient

from playground.common import ASSETS
from playground.evaluate import digest
from playground.paired import Paired
from playground.server import app, new_trial
from playground.stroke_study import COUNT, GROUPS, code, describe, fit, predict, run
from playground.strokes import StrokeTrial, FILE, decide
from playground.timeline import Snapshot


def test_source_only_gate_and_frozen_summary():
    d = json.loads(FILE.read_text())
    file = ASSETS/"stroke-pairs.json"
    assert digest(file) == d["records_sha"] and code() == d["code"]
    rows = json.loads(file.read_text())
    assert len(rows) == len(GROUPS)*COUNT == len({r["seed"] for r in rows}) == d["n"]
    assert sum(not r["locked"] for r in rows) == d["pairs"]
    with pytest.raises(ValueError):
        fit(rows)
    thresholds = fit([r for r in rows if r["group"] == "source"])
    assert thresholds == d["coefficients"]
    assert describe(rows, thresholds) == d["results"]
    for r in rows:
        assert set(r["observation"]) == {"seen","visual","target_ratio","range_ratio"}
        assert (r["retry"] is None) == r["locked"]
        assert predict(r,"stroke",thresholds)==predict(r,"engineering",thresholds)
        if r["locked"]:
            assert predict(r,"repeat",thresholds)==r["accept"]
    assert decide("stroke",dict(target_ratio=1.01),thresholds) is False
    assert decide("stroke",dict(target_ratio=.96),thresholds) is True


@pytest.mark.parametrize("key,seed,labels", [
    ("stroke",4603,("miss","success")),
    ("keycap",5603,("success","success")),
    ("keycap",5637,("success","miss")),
])
def test_live_branches_and_rewind(key, seed, labels):
    worlds = Paired(dict(pair=key,seed=seed),new_trial)
    a,b = worlds.timelines
    while not a.world.deciding: worlds.advance()
    assert b.world.deciding and a.world.observation == b.world.observation
    assert Snapshot(a.world).state.tobytes()==Snapshot(b.world).state.tobytes()
    frame=worlds.frame
    while not worlds.terminal: worlds.advance()
    assert (a.world.terminal,b.world.terminal) == labels
    old = [tl.world.poses() for tl in worlds.timelines]
    worlds.rewind(frame)
    assert a.world.deciding and b.world.deciding
    while not worlds.terminal: worlds.advance()
    assert [tl.world.poses() for tl in worlds.timelines] == old


def test_no_retry_against_fixed_housing():
    w=StrokeTrial(2412,"drawer","repeat")
    while not w.terminal:w.advance()
    assert w.interlock and not w.repeated and w.terminal=="miss" and w.attempts["drawer"]==1


def test_published_example_is_regenerable():
    saved=json.loads((ASSETS/"stroke-pairs.json").read_text())
    example=next(row for row in saved if row["seed"]==5637)
    assert run(("switch",5637))==example
    assert example["observation"]["visual"]>=.013 and example["travel"]<.013


def test_study_request_parameters_and_files():
    base=dict(scene="arm",challenge="gate-door",mode="contact")
    for bad in (dict(seed=True),dict(seed=-1),dict(seed=42.5),dict(mode="coach"),dict(challenge="gate-cup")):
        with pytest.raises(ValueError):new_trial({**base,**bad})
    with TestClient(app,base_url="http://127.0.0.1:7861") as c:
        assert c.get("/api/index").json()["strokes"]
        assert c.get("/api/strokes").json()==json.loads(FILE.read_text())
        assert len(c.get("/api/strokes/records").json())==COUNT*len(GROUPS)
