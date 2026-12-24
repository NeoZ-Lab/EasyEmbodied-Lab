"""Small CPU contract tests. Use tools/check_parity.py for the full native matrices."""
from contextlib import nullcontext
from dataclasses import asdict, replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from easyembodied import panda, piano
from easyembodied.config import EXAMPLES, read_config, resolve
from easyembodied.records import execute
from tools import check_parity


class ActionContracts(unittest.TestCase):
    def test_raw_and_rounded_policies_are_distinct(self):
        cfg = resolve(dict(read_config("panda"), methods=["jepa", "raw_peak"]))
        obs = SimpleNamespace(ratio=1.0004, prompt_peak=1.0)
        decisions = panda._decide(cfg, obs, None)
        self.assertEqual(decisions["jepa"]["action"], "reuse")
        self.assertEqual(decisions["raw_peak"]["action"], "inspect")

    def test_force_plan_respects_existing_experiment_limits(self):
        cfg = read_config(EXAMPLES / "panda-forces.json")
        plan = resolve(cfg)
        self.assertEqual(plan.seed, 900)
        self.assertEqual(plan.parameters.panel["starts"] * len(plan.parameters.panel["forces"]), 108)
        with self.assertRaises(ValueError):
            resolve(dict(cfg, seed=99999))
        with self.assertRaises(ValueError):
            resolve(dict(cfg, parameters=dict(cfg["parameters"], scene="shift")))
        for starts, forces in ((0, [0, 1]), (True, [0, 1]), (1, [0]), (1, [0, 0.0, 1]),
                               (1, [0, 1.51]), (1, [0, -0.1]), (1, [0, True]), (1, "0,1"),
                               (1, [0.5, 1.5]), (1, [i / 10 for i in range(10)])):
            with self.subTest(starts=starts, forces=forces), self.assertRaises(ValueError):
                cfg["parameters"]["panel"] = {"starts": starts, "forces": forces}
                resolve(cfg)

    def test_invalid_presses_are_rejected(self):
        for bad in ([1] * 4, [0] * 6, [2] * 5, [0.5] * 5, "00000"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                piano.presses(bad)


class PandaPhysics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if reason := check_parity.unavailable("panda"):
            raise unittest.SkipTest(reason)

    def test_force_sweep_matches_native_physics_and_prediction_history(self):
        from panda_lab.explore import explore

        cfg = read_config(EXAMPLES / "panda-forces.json")
        forces = [0, 0.25, 1.06]
        cfg["seed"] = 901
        cfg["parameters"]["panel"] = {"starts": 1, "forces": forces}
        rows = execute(resolve(cfg))["trials"]
        native = explore(cfg["seed"], forces)["cases"]
        self.assertEqual(len({r["family"] for r in rows}), 1)
        self.assertEqual([r["id"] for r in rows], [f"pulse-901-{force}" for force in forces])
        for r, ref in zip(rows, native, strict=True):
            self.assertEqual((r["tick"], r["start"]), (ref["frame"], ref["start"]))
            self.assertEqual(r["observation"]["ratio"], ref["peak"])
            self.assertEqual([s["ratio"] for s in r["signals"]], ref["history"])
            for name in ("jepa", "mixed"):
                self.assertEqual(r["decisions"][name]["action"], ref[name])
            for name, path in ref["paths"].items():
                self.assertEqual(r["outcomes"][name], {k: v for k, v in path.items() if k != "frames"})

    def test_physical_choices_without_advice(self):
        from panda_lab import experiment as old
        from playground.practice import question

        paths = old.configure()
        try:
            origin, _ = old.fork("shift-447")
            w = origin.restore()
            self.assertIn("advice", question(w))
            w.use_prediction = False
            for watch in (w.monitor, None):
                w.monitor = watch
                q = question(w)
                self.assertEqual((q["id"], q["frame"]), ("cup", 72))
                self.assertEqual(set(q["choices"]), {"reuse", "inspect"})
                self.assertNotIn("advice", q)
        finally:
            old.configure(paths)

    def test_no_disabled_model_call_or_private_input(self):
        observations = []

        def choose(obs):
            observations.append(asdict(obs))
            return "inspect"

        rows = []
        for mode in ("off", "monitor"):
            cfg = read_config(EXAMPLES / f"panda-{mode}.json")
            cfg["parameters"]["scene"] = "shift"
            plan = resolve(cfg)
            plan = replace(plan, choose=choose, methods=(*plan.methods, "custom"))
            guard = patch("playground.predict.attach", side_effect=AssertionError) if mode == "off" else nullcontext()
            with (guard, patch("playground.cup_policy.votes", side_effect=AssertionError),
                  patch("playground.plans.frozen", side_effect=AssertionError)):
                rows.append(execute(plan)["trials"][0])
        self.assertEqual(len(observations), 2)
        self.assertEqual(observations[0], observations[1])
        self.assertEqual(set(observations[0]), {"robot", "history", "estimated_mm", "estimate_age", "wrist_age",
                                               "wrist_rgb332", "size", "displacement_mm", "ratio", "prompt_peak"})
        self.assertEqual(observations[0]["wrist_age"][-1], 27)
        self.assertEqual(observations[0]["estimate_age"], 21)
        self.assertIsNone(observations[0]["ratio"])
        self.assertIsNone(observations[0]["prompt_peak"])
        self.assertEqual([s["tick"] for s in observations[0]["history"]], list(range(54, 73)))
        self.assertTrue(all(set(s) == {"tick", "tip_m", "width_m", "fingers_m_s", "cup_surface_m",
                                      "pixels", "command"} for s in observations[0]["history"]))
        self.assertEqual([len(r["signals"]) for r in rows], [0, 19])
        self.assertEqual(rows[0]["outcomes"], rows[1]["outcomes"])
        self.assertEqual(rows[0]["decisions"]["custom"]["action"], "inspect")


class PianoPhysics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if reason := check_parity.unavailable("piano"):
            raise unittest.SkipTest(reason)

    def test_stateful_policy_resets_independently_of_condition_order(self):
        cfg = read_config("piano")
        cfg["methods"] = []
        cfg["parameters"]["steps"] = [6]
        with TemporaryDirectory() as folder:
            policy = Path(folder) / "stateful.py"
            policy.write_text("""\
PORTS = ("key.intent5",)
clock = None

def reset():
    global clock
    clock = 0

def choose(obs):
    global clock
    if clock != obs.tick:
        raise ValueError("Policy clock diverged from this episode")
    clock += 1
    return [int(obs.current == i and obs.phase < 4) for i in range(5)]
""", encoding="utf-8")

            def run(order):
                cfg["parameters"]["conditions"] = order
                rows = execute(resolve(cfg, policy=policy))["trials"]
                self.assertEqual([r["group"] for r in rows], order)
                return {r["group"]: (r["outcomes"]["custom"], r["streams"]["custom"]) for r in rows}

            forward = run(["clean", "delay2"])
            reverse = run(["delay2", "clean"])
            self.assertEqual(forward, reverse)
            self.assertGreater(forward["clean"][0]["played"], 0)
            self.assertNotEqual(forward["clean"][1], forward["delay2"][1])

    def test_silent_policy_bypasses_expert_and_changes_sound(self):
        cfg = read_config("piano")
        cfg["parameters"].update(steps=[6], conditions=["clean"])
        cfg["methods"] = ["auto"]
        plan = resolve(cfg)
        expert = execute(plan)["trials"][0]["outcomes"]["auto"]
        seen = []

        def silent(obs):
            seen.append(asdict(obs))
            return [0] * 5

        with patch("playground.piano.Piano.play", side_effect=AssertionError):
            row = execute(replace(plan, methods=("custom",), choose=silent))["trials"][0]
        muted = row["outcomes"]["custom"]
        self.assertEqual(muted["start"], expert["start"])
        self.assertNotEqual(muted["final"], expert["final"])
        self.assertGreater(expert["played"], 0)
        self.assertEqual((muted["ok"], muted["played"], muted["f1"]), (False, 0, 0))
        trace = row["streams"]["custom"]
        self.assertEqual(len(trace), muted["end"] + 1)
        self.assertEqual(set(trace[-1]), {"observation"})
        self.assertEqual(seen, [s["observation"] for s in trace[:-1]])
        self.assertEqual(set(seen[0]), {"tick", "step", "phase", "current", "next_key", "angle_rad",
                                        "speed_rad_s", "finger_rad", "previous"})

    def test_delay_cannot_change_a_pre_actuation_decision(self):
        cfg = read_config("piano")
        cfg["parameters"].update(steps=[8], conditions=["clean", "delay2"])
        cfg["seed"] = 7  # Hold out a different delay position from the parity panel.
        cfg["methods"] = []
        clean, delayed = execute(resolve(cfg, policy=EXAMPLES / "keys.py"))["trials"]
        a, b = clean["streams"]["custom"], delayed["streams"]["custom"]
        t = delayed["disturbance"][0][0] - 1
        self.assertEqual(a[:t], b[:t])
        self.assertEqual(a[t]["observation"], b[t]["observation"])
        self.assertEqual(a[t]["intent"], b[t]["intent"])
        self.assertNotEqual(a[t]["applied"], b[t]["applied"])
        self.assertEqual(b[t + 1]["observation"]["previous"], tuple(b[t]["intent"]))
        self.assertNotEqual(a[t + 1]["observation"]["angle_rad"], b[t + 1]["observation"]["angle_rad"])
        self.assertNotEqual(clean["outcomes"]["custom"]["onsets"], delayed["outcomes"]["custom"]["onsets"])


if __name__ == "__main__":
    unittest.main()
