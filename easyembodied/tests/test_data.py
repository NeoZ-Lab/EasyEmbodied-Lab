"""Small preflight tests for the pilot. No simulator, numpy or LeRobot imports needed."""
from copy import deepcopy
import unittest

from easyembodied import data


def blocked_press():
    """One synthetic transition. An intended press was blocked before it reached the hand."""
    rest = [0] * 5
    intent = [1, 0, 0, 0, 0]
    before = dict(tick=0, step=6, phase=0, current=0, next_key=2, previous=rest,
                  angle_rad=rest, speed_rad_s=rest, finger_rad=rest)
    after = dict(before, tick=1, phase=1, previous=intent)
    trace = [dict(observation=before, intent=intent, applied=rest, onsets=[]),
             dict(observation=after)]
    outcome = dict(end=1, onsets=[], intended_sha256=data.digest([intent]),
                   action_sha256=data.digest([rest]))
    return dict(streams=dict(auto=trace), outcomes=dict(auto=outcome), score=[[1, 0], [7, 2]])


class Isolation(unittest.TestCase):
    def test_first_request_is_retained_without_mutating_warmup(self):
        zero = [0] * 5
        x = [[t] + [0] * 31 for t in range(47)]
        raw = {s: [(x, [zero] * 31 + [[int(k == i) for k in range(5)]] * 16)]
               for i, s in enumerate(data.SPLITS)}
        before = deepcopy(raw)
        playing = data.playing(raw)
        self.assertEqual(raw, before)
        self.assertEqual(playing["train"][0], (x[31:], [[1, 0, 0, 0, 0]] * 16))
        for pair in data.overlap(raw).values():
            self.assertEqual(pair["steps_1"], dict(matches=31, total=47, last_source_tick=30))
            self.assertEqual(pair["steps_16"], dict(matches=16, total=32, last_source_tick=30))
        for pair in data.overlap(playing, offset=31).values():
            self.assertEqual(pair["steps_1"], dict(matches=0, total=16, last_source_tick=None))
            self.assertEqual(pair["steps_16"], dict(matches=0, total=1, last_source_tick=None))
        with self.assertRaisesRegex(ValueError, "Empty"):
            data.playing(raw, first_onset=48)

    def test_overlap_respects_float32_actions_and_episode_boundaries(self):
        def episode(n, value=1.0, request=0):
            return [[value] * 32] * n, [[request] * 5] * n

        counts = data.overlap(dict(train=[episode(8), episode(8)],
                                   validation=[episode(16, 1 + 1e-10)], test=[episode(16, request=1)]))
        # Same float32 rows, counted once per query. Never join the two short episodes.
        self.assertEqual(counts["validation_vs_train"]["steps_1"]["matches"], 16)
        self.assertEqual(counts["validation_vs_train"]["steps_16"]["matches"], 0)
        self.assertEqual(counts["test_vs_train"]["steps_1"]["matches"], 0)

    def test_default_plan_and_order(self):
        plan = data.read_config(str(data.EXAMPLES / "collection.json"))
        rows = data.planned(plan)
        self.assertEqual([len(plan[s]) for s in data.SPLITS], [4, 2, 2])
        self.assertEqual(len({data.melody_tags(n, m)[1] for _, n, m in rows}), 8)
        scrambled = {s: dict(reversed(list(v.items()))) for s, v in plan.items()}
        self.assertEqual(rows, data.planned(scrambled))

    def test_parent_transposition_and_prefix(self):
        a = data.melody_tags("root", "0123012301230123")
        for parent, shifted in [("other", "1234123412341234"), ("other", "0123014432103421"),
                                ("root", "4321432123421012")]:
            b = data.melody_tags(parent, shifted)
            with self.subTest(parent=parent, melody=shifted):
                data.check_groups([("train", a), ("train", b)])
                with self.assertRaisesRegex(ValueError, "Shared"):
                    data.check_groups([("train", a), ("test", b)])

    def test_transitive_split_violation(self):
        a = ("parent", "r")
        b = ("trajectory", "same")
        with self.assertRaisesRegex(ValueError, "Shared trajectory"):
            data.check_groups([("train", (a,)), ("train", (a, b)), ("validation", (b,))])

    def test_observation_before_intention(self):
        trial = blocked_press()
        x, u, applied = data.frames(trial)
        self.assertEqual((len(x), len(u), len(x[0])), (2, 1, 32))
        self.assertEqual(x[0][-5:], [0] * 5)
        self.assertEqual(x[1][-5:], list(u[0]))
        self.assertNotEqual(u, applied)

    def test_rejects_corruption(self):
        sample = blocked_press()
        for bad in [dict(faults=[1]), dict(phase=2), dict(next_key=3), dict(tick=1),
                    dict(previous=[1] * 5), dict(angle_rad=[float("nan")] * 5)]:
            trial = deepcopy(sample)
            trial["streams"]["auto"][0]["observation"].update(bad)
            with self.subTest(fields=list(bad)), self.assertRaises(ValueError):
                data.frames(trial)
        for bad in [dict(intent=[1] * 5), dict(applied=[1] * 5), dict(onsets=[72])]:
            trial = deepcopy(sample)
            trial["streams"]["auto"][0].update(bad)
            with self.subTest(fields=list(bad)), self.assertRaises(ValueError):
                data.frames(trial)
        sample["streams"]["auto"].pop()
        with self.assertRaises(ValueError):
            data.frames(sample)
