"""No simulator, key or network is needed for the protocol and clip tests."""
from copy import deepcopy
import base64
import gzip
import json
import struct
from threading import Barrier, Event
import unittest

from easyembodied.games.courses import CLASSIC, COURSES, HANDS, HARD, HUMANOID
from easyembodied.games.players import Field, ask, catalog, index_of, prompt
from easyembodied.games.report import page, standings, verify
from easyembodied.games.skills import BOTS, HOLD, Skill, bot, menu
from tools.build_races import ADVANCED, LEAGUE, read
from tools.build_race_meshes import GO2_NOTICE, OUTPUT, PREFIX


def reply(data, pick):
    return (dict(model=data["model"], choices=[dict(finish_reason="stop", message=dict(content=pick))],
                 usage=dict(total_tokens=12)), dict(elapsed_ms=3))


class Protocol(unittest.TestCase):
    def test_courses(self):
        self.assertEqual((len(CLASSIC), len(HARD), len(COURSES)), (5, 5, 10))
        hands = set()
        for c in COURSES.values():
            self.assertEqual(c.stages[-1].kind, "finish")
            self.assertEqual(sorted(c.stages, key=lambda s: s.x), list(c.stages))
            for s in c.stages:
                if s.kind in HUMANOID:
                    hands.add(c.key)
                    self.assertEqual(c.robots, ("g1",))
        self.assertEqual(len(hands), 6)

    def test_robot_mesh_packs(self):
        source = OUTPUT.read_text()
        self.assertIn("Safe Robotics Lab", source)
        self.assertIn("Unitree Robotics", source)
        self.assertIn(GO2_NOTICE.read_text(encoding="utf-8"), source)
        packs = json.loads(source.split(PREFIX, 1)[1].strip().removesuffix(";"))
        for name, count, links in (("go2", 33, 13), ("g1", 29, 24)):
            raw = gzip.decompress(base64.b64decode(packs[name], validate=True))
            size, = struct.unpack("<I", raw[:4])
            header = json.loads(raw[4:4+size])
            self.assertEqual(len(header["pieces"]), count)
            self.assertEqual(set(p[0] for p in header["pieces"]), set(range(links)))
            self.assertEqual({p[1] for p in header["pieces"]}, set(header["surfaces"]))
            for fine, detailed in header["surfaces"].values():
                self.assertGreaterEqual(detailed[2], fine[2])
                for offset, vertices, faces, low, scale in (fine, detailed):
                    self.assertEqual(len(low), 3)
                    self.assertTrue(all(v > 0 for v in scale))
                    indices = struct.unpack_from(f"<{3*faces}H", raw, 4+size+offset+6*vertices)
                    self.assertLess(max(indices), vertices)

    def test_index(self):
        for valid in ("1", "[1]", "<think>ignored</think>1", "[unused16]ignored[unused17] 1"):
            self.assertEqual(index_of(valid, 3), 1)
        for invalid in (None, [], "", "true", "-1", "3", "<think>1", "[1,2]", "drive 1", "1.8"):
            self.assertIsNone(index_of(invalid, 3))

    def test_templates_and_catalogue(self):
        class Fake:
            def exchange(self, data=None):
                if not data:
                    return dict(data=[dict(id=v) for v in (
                        "qwen3-8b", "faster-whisper-large", "qwen3-tts-a", "openpangu-embedded-7b-v1.1",
                        "chatbit_30b", "chatbit_30b", "bge-m3", "ceep-70b", "deepseek-v4-flash")]), {}
                if data["model"] == "ceep-70b":
                    assert data["response_format"]["json_schema"]["schema"]["enum"] == [0, 1]
                if data["model"] == "qwen3-8b":
                    assert data["messages"][1]["content"].endswith("/no_think")
                if data["model"] == "other-chat":
                    assert set(data) == {"model", "temperature", "stream", "max_tokens", "messages"}
                return reply(data, "1")
        gateway = Fake()
        self.assertEqual(len(catalog(gateway)), 5)
        for name in [*catalog(gateway), "other-chat"]:
            self.assertEqual(ask(gateway, name, "test", 2)["pick"], 1)

    def test_synchronization_and_late_reply(self):
        barrier = Barrier(3, timeout=1)
        released = Event()

        class Remote:
            def exchange(self, data):
                barrier.wait()
                if data["model"] == "slow":
                    released.wait(timeout=2)
                return reply(data, "0")

        obs = dict(boost=True, stage="finish", routes=["finish"])
        with Field(["fast", "slow", "third"], Remote(), .2) as field:
            votes = field.choose({i: deepcopy(obs) for i in range(3)})
            released.set()
        self.assertEqual([votes[i]["status"] for i in range(3)], ["ok", "timeout", "ok"])
        self.assertIsNone(votes[1]["pick"])
        self.assertEqual(obs, dict(boost=True, stage="finish", routes=["finish"]))

    def test_no_raw_text_or_hidden_choices(self):
        class Remote:
            def exchange(self, data):
                return reply(data, "bad secret reply")
        record = ask(Remote(), "model", "something", 3)
        self.assertEqual(record["status"], "format")
        self.assertNotIn("secret", json.dumps(record))
        obs = dict(stage="gate", routes=["press", "draft"], boost=True)
        choices = menu(obs)
        self.assertIn(Skill("press", "vla", True), choices)
        self.assertIn(Skill("draft", "slam"), choices)
        self.assertEqual(choices[-1], HOLD)
        self.assertNotIn("seed", prompt(obs, choices))
        self.assertFalse(any(s.boost for s in menu(dict(obs, boost=False))))

    def test_points_ties_and_dnf(self):
        record = dict(names=["a", "b", "c", "d"], results=[
            dict(lane=i, rank=rank, tick=tick)
            for i, (rank, tick) in enumerate([(1, 23), (1, 23), (3, 24), (None, None)])])
        rows = standings([record])
        self.assertEqual([v["points"] for v in rows], [2.5, 2.5, 1., 0.])


class Clips(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = read()

    def test_validated_chapters(self):
        self.assertEqual([r["course"]["key"] for r in self.records], list(CLASSIC))
        advanced = read(ADVANCED)
        self.assertEqual([r["course"]["key"] for r in advanced], list(HARD))
        for heat in self.records + advanced:
            verify(heat)
            self.assertEqual(heat["frames"][0][0], 0)
            self.assertTrue(all(p[0] == 0 for p in heat["frames"][0][2:]))
            self.assertEqual(len(heat["rig"]), 23 if heat["robot"] == "g1" else 12)
            self.assertEqual(set(d["lane"] for d in heat["decisions"] if not d["tick"]),
                             set(range(len(heat["names"]))))
            for row in heat["decisions"]:
                self.assertNotIn("seed", row["view"])
                self.assertNotIn("phases", row["view"])
                self.assertEqual(row["menu"], [s.label() for s in menu(row["view"])])
                for name in BOTS:
                    options = menu(row["view"])
                    self.assertIn(bot(name, row["view"], options), range(len(options)))
            for i, result in enumerate(heat["results"]):
                events = [e for e in heat["events"] if e.get("lane") == i]
                self.assertLessEqual(sum(e["kind"] == "boost" for e in events), 1)
                if result["rank"] is None:
                    continue
                self.assertEqual([e["stage"] for e in events if e["kind"] == "clear"],
                                 list(range(len(heat["course"]["stages"])-1)))
                for j, s in enumerate(heat["course"]["stages"]):
                    if s["kind"] in HANDS:
                        touches = [e for e in events if e["kind"] == "hand" and e["stage"] == j]
                        self.assertEqual(len(touches), 2 if s["kind"] in ("dual", "code") else 1)
                        if s["kind"] == "code":
                            expected = [0, 1] if s["side"] > 0 else [1, 0]
                            self.assertEqual([e["side"] for e in touches], expected)
                        for e in touches:
                            self.assertGreaterEqual(e["amount"], 6.87 if e["unit"] == "deg" else 9.)

    def test_offline_and_wrong_rank(self):
        heat = deepcopy(self.records[1])
        html = page([heat])
        self.assertNotIn("<script src=", html)
        self.assertNotIn('href="arena.css"', html)
        self.assertIn("window.RACE_CLIPS=", html)
        self.assertIn(GO2_NOTICE.read_text(encoding="utf-8"), html)
        with self.assertRaisesRegex(ValueError, "physics step"):
            verify(dict(heat, step_ms="5"))
        heat["results"][0]["rank"] = 77
        with self.assertRaisesRegex(ValueError, "Finish mismatch"):
            verify(heat)

    def test_ten_models_in_each_cup_heat(self):
        heats = read(LEAGUE)
        self.assertEqual([r["course"]["key"] for r in heats], list(CLASSIC))
        self.assertEqual(len(set(heats[0]["names"])), 10)
        for heat in heats:
            verify(heat)
            self.assertEqual(heat["names"], heats[0]["names"])
            self.assertTrue(all(d["version"] for d in heat["decisions"] if d["status"] == "ok"))
        table = standings(heats)
        self.assertEqual(sum(x["finishes"] for x in table), 49)
        self.assertEqual((table[0]["name"], table[0]["points"]), ("deepseek-v4.1-flash", 36))
        for original, hard in zip(heats, read(ADVANCED), strict=True):
            self.assertEqual(hard["names"], original["names"])
            self.assertEqual(hard["robot"], original["robot"])
            self.assertEqual(hard["seed"], original["seed"])
            self.assertEqual(hard["limit"], original["limit"])
            self.assertEqual(hard["round_ticks"], original["round_ticks"])
            self.assertEqual(hard["line_source"], "resimulated")
            self.assertEqual(set(hard["lane_checks"]), {"pair", "reverse"})
            for result in hard["results"]:
                if result["rank"] is None:
                    continue
                before, current = [f for f in hard["line"] if f[0] in
                                   (result["tick"]-hard["step_ms"], result["tick"])]
                self.assertLess(before[result["lane"]+1], 0)
                self.assertGreaterEqual(current[result["lane"]+1], 0)
            for e in hard["events"]:
                if e["kind"] == "dock":
                    self.assertGreaterEqual(e["displacement"], 1.3)
                    self.assertEqual({g["side"] for g in hard["events"] if g["kind"] == "grip"
                                      and g["lane"] == e["lane"] and g["tick"] <= e["tick"]}, {0, 1})
