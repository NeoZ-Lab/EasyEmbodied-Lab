"""Exercise the bundled data without the recording archive or model dependencies."""

import contextlib
import dataclasses
import hashlib
import io
import json
import unittest
from collections import Counter
from importlib.resources import files
from unittest.mock import patch

from first_lab import __main__ as cli
from first_lab import evaluation as ev
from first_lab.policy import combine, geometry, references


def baseline(obs):
    return "reuse" if obs.robot == "panda" else "lift"


class ReplayTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records, cls.actions, cls.outcomes = ev.run(baseline)
        cls.stats = ev.summarize(cls.actions, cls.outcomes)

    def test_published_measurements(self):
        # Detect even changes to low scores that leave all winning votes intact.
        for path, expected in [
            ("inputs.json", "25f38a189a5692dce2466a9b11e6510c335eb3f8c6fb89ac9f02c45c98d61c0b"),
            ("outcomes.json", "4a95d2237c4aefacbbff950cd240ee2b6ebcdd5dbdea9441c6282cc2f4a95560"),
        ]:
            text = files("first_lab").joinpath("data", path).read_text(encoding="utf-8")
            self.assertEqual(hashlib.sha256(text.encode()).hexdigest(), expected)

    def test_recorded_menu_and_shared_starts(self):
        self.assertEqual(len(self.records), 108)
        self.assertEqual(sum(map(len, self.outcomes.values())), 276)
        starts = Counter(map(cli.start_group, self.records))
        self.assertEqual(Counter(starts.values()), {2: 24, 5: 12})
        self.assertEqual(cli.start_group("shift-1"), cli.start_group("normal-1"))
        self.assertEqual(cli.start_group("g1-6"), cli.start_group("g1-9"))
        self.assertNotEqual(cli.start_group("g1-4"), cli.start_group("g1-5"))
        for key, choices in self.actions.items():
            self.assertTrue(set(choices.values()) <= set(self.outcomes[key]))

    def test_reference_totals_and_direction(self):
        policies = ["mine", "mixed", "jepa", "mask", "no_jepa", "raw", "always"]
        for group, expected in [
            ("normal", [24] * 7),
            ("shift", [17, 23, 24, 17, 17, 17, 24]),
            ("g1", [24, 60, 60, 60, 60, 36, 60]),
        ]:
            self.assertEqual([self.stats[group][p]["successes"] for p in policies], expected)
        shift = self.stats["shift"]
        self.assertNotIn("geometry", shift)
        self.assertEqual(shift["jepa"]["wins"], ["shift-447"])
        self.assertEqual(len(shift["no_jepa"]["losses"]), 6)
        self.assertEqual(shift["no_jepa"]["both"], 17)
        self.assertAlmostEqual(shift["no_jepa"]["mean_saved_s"], -6.32)
        g1 = self.stats["g1"]
        for same in ("geometry", "no_jepa", "mask"):
            self.assertEqual(g1[same]["changed"], [])
        self.assertEqual(len(g1["jepa"]["changed"]), 23)
        self.assertAlmostEqual(g1["jepa"]["mean_saved_s"], -1.2513333333)

    def test_first_edit(self):
        def choose(obs):
            if obs.robot == "panda":
                return "inspect" if obs.ratio > 1 else "reuse"
            return "lift"

        _, decisions, outcomes = ev.run(choose)
        stats = ev.summarize(decisions, outcomes)
        self.assertEqual(stats["shift"]["mine"], self.stats["shift"]["jepa"])
        self.assertEqual(stats["g1"], self.stats["g1"])

    def test_votes_guard_and_timing(self):
        for key, expected in [
            ("shift-1", ("inspect", "fallback")), ("shift-447", ("reuse", "agreed")),
            ("g1-1", ("align", "veto")), ("g1-2", ("lift", "quiet")),
            ("g1-4", ("lift", "disagree")), ("g1-6", ("hold", "agreed")),
        ]:
            self.assertEqual(combine(self.records[key], mode="mixed"), expected)
        tie = self.records["g1-0"].with_jepa[1]
        self.assertEqual(tie.scores[1], tie.scores[2])
        self.assertEqual(tie.choice, "hold")
        one = ev.paired(["g1-6"], "jepa", self.actions, self.outcomes)
        miss = ev.paired(["g1-6"], "base", self.actions, self.outcomes)
        self.assertEqual(one["mean_saved_s"], -2.92)
        self.assertIsNone(miss["mean_saved_s"])
        self.assertIsNone(miss["mean_success_s"])

    def test_thresholds_and_disabled_signal(self):
        for key in ("shift-1", "g1-0"):
            obs = dataclasses.replace(self.records[key], ratio=1)
            self.assertEqual(references(obs)["jepa"], baseline(obs))
            changed = dataclasses.replace(obs, ratio=1.001, with_jepa=obs.without_jepa)
            self.assertEqual(references(changed)["no_jepa"], references(obs)["no_jepa"])
            self.assertNotEqual(references(changed)["jepa"], baseline(obs))
        for gap, offset, action in [(55, 42, "lift"), (83, -42, "lift"), (54, 0, "align"),
                                    (84, 0, "hold"), (84, -43, "align"), (84, None, "align")]:
            obs = dataclasses.replace(self.records["g1-6"], gap_mm=gap, offset_mm=offset)
            self.assertEqual(geometry(obs), action)

    def test_choose_receives_only_frozen_inputs_before_outcomes_load(self):
        with patch.object(ev, "read_data", wraps=ev.read_data) as load:
            def choose(obs):
                load.assert_called_once_with("inputs.json")
                self.assertEqual(set(dataclasses.asdict(obs)),
                                 {"robot", "ratio", "with_jepa", "without_jepa", "gap_mm", "offset_mm"})
                with self.assertRaises(dataclasses.FrozenInstanceError):
                    obs.ratio = 0
                return baseline(obs)

            ev.run(choose)
            load.assert_called_with("outcomes.json")

    def test_invalid_actions_and_records(self):
        for key, bad in [("shift-1", "lift"), ("g1-1", "inspect"), ("g1-3", []), ("g1-6", None)]:
            with self.assertRaisesRegex(ValueError, "Choose from"):
                ev.run(lambda obs: bad, case=key)
        original = ev.read_data("inputs.json")["cases"]["shift-1"]
        for patch_data in [{"ok": True}, {"ratio": float("nan")}, {"with_jepa": [[1, 1], [0, 1]]}]:
            with self.assertRaises(ValueError):
                ev.observation({**original, **patch_data})
        with self.assertRaises(ValueError):
            ev.validate_outcomes(self.records, {**self.outcomes, "g1-0": {}})

    def test_cli(self):
        def output(*args):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf), patch.object(cli, "choose", baseline):
                cli.main(args)
            return buf.getvalue()

        self.assertIn("Panda 移杯", output("--lang", "zh"))
        self.assertIn("shift-447", output())
        self.assertEqual(json.loads(output("--json"))["groups"], self.stats)
        case = json.loads(output("--case", "shift-447", "--json"))
        self.assertFalse(case["recorded_branches"][case["choices"]["mixed"]]["ok"])
        self.assertTrue(case["recorded_branches"][case["choices"]["jepa"]]["ok"])
