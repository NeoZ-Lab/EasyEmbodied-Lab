"""Native shared-step, contact, reset and driver checks for games."""
import numpy as np
import pytest
from fastapi.testclient import TestClient

from easyembodied.games.courses import COURSES, HZ, ROUND, Course, Stage
from easyembodied.games.players import Field
from easyembodied.games.report import verify
from easyembodied.games.server import application
from easyembodied.games.skills import menu
from playground.race.match import Match
from playground.race.navigation import LandmarkSLAM, camera, evaluate_vla, vla


def race(course, names, robot=None):
    game = Match(course, names, 7, robot=robot)
    with Field(names) as field:
        packet = game.run(field)
    verify(packet)
    return packet


def test_clock_and_same_command_tie():
    straight = Course("straight", "直线", "Straight", (Stage("finish", 3.),))
    game = Match(straight, ["pilot", "pilot"], 12)
    initial = game.world.d.time
    views = game.views()
    assert views[0] == views[1]
    with Field(game.names) as field:
        votes = field.choose(views)
        assert game.world.d.time == initial
        game.advance(views, votes)
        assert abs(game.world.d.time - initial - ROUND/HZ) < 1e-8
        packet = game.run(field)
    assert [r["rank"] for r in packet["results"]] == [1, 1]
    assert packet["results"][0]["tick"] == packet["results"][1]["tick"]
    assert packet["step_ms"] == 5
    assert packet["line"][-1][0] == packet["results"][0]["tick"]
    assert all(x >= 0 for x in packet["line"][-1][1:])


def test_one_lane_resets_no_boost_refund():
    game = Match(COURSES["surf"], ["surfer", "pilot"], 17)
    left, right = game.robots
    left.burst_end = 4000
    left.pose[1] += 2.
    before = right.pose.copy()
    game.judge()
    assert left.restarts == 1 and right.restarts == 0
    assert not game.views()[0]["boost"] and left.resume == 2*HZ
    assert np.array_equal(right.pose, before)


def test_gate_trigger_and_lane_swap():
    course = Course("shared", "闸机", "Shared", (Stage("gate", 4., side=.94, hold=6.), Stage("finish", 6.)))
    left = race(course, ["pilot", "rival"])
    right = race(course, ["rival", "pilot"])
    for i, heat in enumerate((left, right)):
        presses = [e for e in heat["events"] if e["kind"] == "press"]
        assert len(presses) == 1 and presses[0]["lane"] == i and presses[0]["mm"] >= 2.9
        assert all(r["tick"] for r in heat["results"])
        assert [e["kind"] for e in heat["events"] if e["kind"] in ("press", "open")] == ["press", "open"]
    assert [r["tick"] for r in left["results"]] == [r["tick"] for r in right["results"]][::-1]


@pytest.mark.parametrize("kind", ("button", "lever", "dual"))
def test_only_own_hand_can_unlock(kind):
    course = Course(kind, kind, kind, (Stage(kind, 2.8), Stage("finish", 4.4)))
    with pytest.raises(ValueError, match="requires G1"):
        Match(course, ["pilot", "scout"], 0, robot="go2")
    game = Match(course, ["pilot", "scout"], 0)
    dock = game.world.stations[0, 0]
    dock.travel[0][0] = .15
    dock.touch(0, 0, dock.hands[1], game.emit)
    dock.touch(0, 0, game.world.stations[0, 1].hands[0], game.emit)
    assert dock.unlock is None and not dock.used
    packet = race(course, ["pilot", "scout"])
    assert packet["step_ms"] == 2 and all(r["tick"] for r in packet["results"])
    for i in (0, 1):
        ops = [e for e in packet["events"] if e.get("lane") == i and e["kind"] == "hand"]
        assert {e["side"] for e in ops} == ({0, 1} if kind == "dual" else {i})
        assert all(e["amount"] >= (6.87 if kind == "lever" else 9) for e in ops)


def test_no_response_means_hold():
    game = Match(COURSES["canyon"], ["pilot", "surfer"], 1)
    game.advance(game.views(), {0: dict(pick=None, status="timeout"), 1: dict(pick=0, status="ok")})
    assert game.decisions[0]["command"] == "hold" and game.robots[0].pose[0] < .1
    assert game.robots[1].pose[0] > .6
    assert all(not s.boost for s in menu(dict(game.views()[1], boost=False)))


def test_slam_and_visual_command():
    tracker = LandmarkSLAM(0.)
    tracker.observe(7, 1., 0.)
    for _ in range(50):
        tracker.predict(np.array([.6, 0.]))
    tracker.observe(7, .5, 0.)
    assert .50 < tracker.mean[0] < .6 and tracker.cov.shape == (4, 4)
    image = camera(np.array([[.8, .82], [.8, -.82]]))
    assert vla(image, "follow cyan")[1] > .25 and vla(image, "follow amber")[1] < -.25
    assert max(evaluate_vla()["mae_mps"]) < .01


def test_local_arena_no_model_credentials():
    origin = "http://127.0.0.1:7880"
    with TestClient(application(), base_url=origin) as client:
        assert client.get("/games/").status_code == 200
        config = client.get("/games/config").json()
        assert config["models"] == [] and len(config["courses"]) == 10
        assert len(config["series"]["hard"]) == len(config["series"]["classic"]) == 5
        with client.websocket_connect("ws://127.0.0.1:7880/games/race", headers={"origin": origin}) as ws:
            ws.send_json(dict(course="canyon", names=["human", "pilot"], seed=2, robot="go2"))
            assert ws.receive_json()["race"]["tick"] == 0
            prompt = ws.receive_json()
            assert prompt["type"] == "turn" and prompt["choices"][0] == "left/slam"
            ws.send_json(dict(pick=0))
            block = ws.receive_json()
            assert block["tick"] == ROUND and len(block["decisions"]) == 2


def test_ordered_lock_rejects_wrong_hand_and_requires_both():
    game = Match(COURSES["cipher"], ["pilot", "scout"], 0)
    dock = game.world.stations[0, 0]
    for value in dock.travel:
        value[0] = .010
    dock.touch(0, 0, dock.hands[0], game.emit)
    assert not dock.used and dock.wrong == 1
    dock.touch(10, 1, dock.hands[1], game.emit)
    assert not dock.used
    dock.touch(2000, 1, dock.hands[1], game.emit)
    assert dock.used == {1} and dock.unlock is None
    dock.touch(2900, 0, dock.hands[0], game.emit)
    assert dock.unlock == 2900
    assert game.world.stations[0, 1].unlock is None


def test_no_floor_between_planks_and_real_mechanism_motion():
    import mujoco as mj
    game = Match(COURSES["skyway"], ["pilot", "scout"], 102)
    m, d = game.world.m, game.world.d
    y = game.robots[0].base
    def height(offset):
        point = np.array([3.7, y + offset, 1.])
        return mj.mj_ray(m, d, point, np.array([0.,0.,-1.]), None, 1, -1, np.array([-1], np.int32))
    assert height(-.91) == pytest.approx(1.)
    assert height(-.35) < 0.
    start = game.frames[0][1][0]
    game.advance(game.views(), {lane: dict(status="ok", pick=0) for lane in (0, 1)})
    assert abs(start-game.frames[-1][1][0]) > .01
    assert len(game.frames[-1][1]) == 6


def test_cargo_has_no_motor_and_moves_by_physical_hand_contact():
    c = Course("load", "推车", "Push", (Stage("cargo", 3.1), Stage("finish", 6.2)))
    game = Match(c, ["pilot", "scout"], 10)
    assert game.world.m.nu == 2 * 23
    with Field(game.names) as field:
        record = game.run(field)
    for lane in (0, 1):
        events = [e for e in record["events"] if e.get("lane") == lane]
        assert {e["side"] for e in events if e["kind"] == "grip"} == {0, 1}
        dock, = [e for e in events if e["kind"] == "dock"]
        assert dock["displacement"] >= 1.30
        assert record["results"][lane]["tick"] > dock["tick"]


def test_rotor_and_pendulum_are_joint_states_and_share_the_start():
    game = Match(COURSES["vortex"], ["pilot", "surfer"], 12)
    start = game.frames[0][1][1:]
    assert start[::2] == start[1::2]
    assert set(game.views()[0]["routes"]) == {"left","right","rush_left","rush_right"}
    with Field(game.names) as field:
        views = game.views()
        game.advance(views, field.choose(views))
    after = game.frames[-1][1][1:]
    assert all(abs(a-b) > .01 for a,b in zip(start, after))
    assert after[::2] == after[1::2]
