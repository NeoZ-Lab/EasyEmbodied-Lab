"""Grouped, causal Panda training contracts. Author ZZH."""
from dataclasses import asdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from easyembodied.config import EXAMPLES, Run, read_config, resolve
from easyembodied.intervention import features, load_model, metrics, predict, utility
from easyembodied.intervention.evaluation import grouped_interval
from easyembodied.intervention.integrity import validate
from easyembodied.intervention.model import DIMS, FIELDS
from easyembodied.intervention.study import COST, PLAN, label, protocol, read, register, write
from easyembodied.panda import Options, TASK, _trial
from easyembodied.records import digest


def fixture():
    """A valid shape with equal no-op/rescue/harm logits, used only to test loading."""
    layers = []
    prev = 1
    for width in DIMS:
        layers.append(dict(weight=[[0] * prev for _ in range(width)], bias=[0] * width))
        prev = width
    model = dict(schema=1, view="jepa", fields=FIELDS["jepa"], mean=[0.], scale=[1.],
                 cost=COST, layers=layers, probe=dict(x=[2.], delta=-COST["check"]))
    return dict(model, sha256=digest(model))


class Protocol(unittest.TestCase):
    def test_prespecified_groups_and_costs(self):
        plan = read(PLAN)
        spec = protocol(plan)
        self.assertEqual(spec["opportunity"], 72)
        for update in (dict(validation=plan["test"]), dict(train=[900, 911]),
                       dict(train=[1000, 1116]), dict(test=[0, 1]),
                       dict(novel=[0.25]), dict(forces=[1.2]),
                       dict(forces=[0, True]), dict(fit_seeds=[3, 3])):
            with self.assertRaises(ValueError):
                protocol(dict(plan, **update))

    def test_coverage_pairs_same_budget_and_stratifies_unseen_forces(self):
        from easyembodied.intervention.coverage import protocol2
        spec = protocol2()
        schedule = spec["schedule"]
        seen_grid = set(spec["plan"]["forces"] + spec["plan"]["novel"])
        draws = [f for _, f, split, arm in schedule if f and arm != "grid"]
        self.assertEqual(len(set(draws)), 168 * 8)
        self.assertFalse(seen_grid & set(draws))
        for seed in range(3200, 3368):
            own = [(f, arm) for parent, f, _, arm in schedule if parent == seed]
            self.assertEqual(own.count((0, "both")), 1)
            self.assertEqual([int(f * 8 / 1.5) for f, arm in own if f and arm != "grid"], list(range(8)))
            if seed < 3272:
                for name in ("grid", "varied"):
                    self.assertEqual(sum(arm in ("both", name) for f, arm in own), 9)
            else:
                self.assertEqual(len(own), 9)

    def test_rejects_cross_study_reused_seeds_states_and_observations(self):
        from easyembodied.intervention.verify import _cross_study
        a = dict(reset_seed=1, family="a", start="x", wrist_sha256="w1", observation_sha256="o1")
        b = dict(reset_seed=2, family="b", start="y", wrist_sha256="w2", observation_sha256="o2")
        _cross_study(dict(test=[a]), [b])
        for k in a:
            with self.assertRaisesRegex(ValueError, k):
                _cross_study(dict(test=[a]), [dict(b, **{k: a[k]})])

    def test_test_requires_frozen_models_and_a_fresh_root(self):
        from easyembodied.intervention.collect import collect
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "registered"
            register(root)
            with self.assertRaises(FileExistsError):
                register(root)
            with self.assertRaises(FileNotFoundError):
                collect(root, "test")
            self.assertFalse((root / "test.jsonl").exists())

    def test_early_failure_costs_deadline(self):
        ok = dict(ok=True, seconds=17.44, violations=0, realigns=0)
        early = dict(ok, ok=False, seconds=5.48)
        late = dict(early, seconds=30)
        hit = dict(ok, realigns=1)
        self.assertEqual(utility(early, "reuse"), utility(late, "reuse"))
        paths = dict(reuse=early, inspect=hit)
        paired = label(paths)
        self.assertEqual((paired["rescue"], paired["harm"], paired["both_saved_s"]), (1, 0, None))
        self.assertAlmostEqual(paired["seconds"], 46.56)
        self.assertAlmostEqual(paired["delta"], 1.15624)
        self.assertAlmostEqual(label(dict(reuse=ok, inspect=ok))["delta"], -.025)
        self.assertEqual(label(dict(reuse=ok, inspect=early))["harm"], 1)

    def test_group_balancing_fees_and_bootstrap(self):
        ok = dict(ok=True, seconds=17.44, violations=0, realigns=0)
        paths = dict(reuse=ok, inspect=ok)
        rows = [dict(family=j // 2, id=str(j), outcomes=paths, label=label(paths)) for j in range(4)]
        with self.assertRaises(ValueError):
            metrics(rows[:3], ["reuse"] * 3)
        a = metrics(rows, ["reuse"] * 4)
        b = metrics(rows, ["inspect"] * 4, fees=[.004] * 4)
        self.assertAlmostEqual(a["mean_u"] - b["mean_u"], .029)
        self.assertEqual(b["nonpositive_checks"], 4)
        self.assertEqual(grouped_interval(rows, [-3, 3, -1, 1], 100), [0., 0.])


class CausalInference(unittest.TestCase):
    def test_no_inference_from_hidden_or_disabled_fields(self):
        obs = dict(ratio=17., displacement_mm=4., prompt_peak=6., id="secret", outcomes="future")
        self.assertEqual(features(obs, "jepa"), [17.])
        self.assertEqual(features(obs, "pair"), [4., 17.])
        self.assertEqual(features(dict(displacement_mm=4.), "depth"), [4.])
        with self.assertRaises(ValueError):
            features(dict(obs, ratio=None), "jepa")
        with self.assertRaises(ValueError):
            features(dict(obs, displacement_mm=None), "pair")

    def test_only_difference_between_joint_and_surface_is_the_peak(self):
        history = [dict(tick=t, cup_surface_m=[.6, .2, .1], pixels=14) for t in range(54, 73)]
        obs = dict(history=history, estimated_mm=[600, 200, 80], displacement_mm=0.)
        self.assertEqual(features(obs, "surface") + [17.], features(dict(obs, ratio=17.), "joint"))
        history[-1]["tick"] = 73
        with self.assertRaises(ValueError):
            features(obs, "surface")

    def test_local_json_policy_and_compatibility(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "weights.json"
            model = fixture()
            write(path, model)
            self.assertEqual(predict(load_model(path), dict(ratio=14.))["action"], "reuse")
            with patch.dict("os.environ", EASYEMBODIED_INTERVENTION=str(path)):
                policy = EXAMPLES / "intervention_policy.py"
                plan = resolve(read_config("panda"), policy=policy)
                self.assertEqual(plan.choose(dict(ratio=14.)), "reuse")
                self.assertEqual(plan.model_sha, model["sha256"])
                with self.assertRaisesRegex(ValueError, "Missing observations"):
                    resolve(read_config(EXAMPLES / "panda-off.json"), policy=policy)
            model["view"] = "depth"
            path.write_text(json.dumps(model))
            with self.assertRaisesRegex(ValueError, "hash"):
                load_model(path)


class PhysicalFork(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tools.check_parity import unavailable
        if reason := unavailable("panda"):
            raise unittest.SkipTest(reason)

    def test_fork_keeps_the_same_physics_and_seals_causal_fields(self):
        from easyembodied.intervention.collect import trial
        from panda_lab import experiment

        previous = experiment.configure()
        try:
            original = _trial(Run(TASK, Options(), ("reuse",), 19, "cpu"), "shift", 19, 1.06)
            called = []

            def record(obs):
                called.append(digest(asdict(obs)))
                return "inspect"

            def observed_branch(*args, **kwargs):
                self.assertEqual(len(called), 1)
                return base(*args, **kwargs)

            base = experiment.branch
            with patch.object(experiment, "branch", observed_branch):
                row = trial(19, 1.06, record)
            self.assertEqual(called, [row["observation_sha256"]])
            validate(row)
            for key in ("family", "start", "observation", "signals"):
                self.assertEqual(original[key], row[key])
            for action, path in original["outcomes"].items():
                self.assertEqual(path, {k: row["outcomes"][action][k] for k in path})
            row["signals"][0]["origin"] += 1
            with self.assertRaisesRegex(ValueError, "sensor window"):
                validate(row)
            row["signals"][0]["origin"] -= 1
            row["label"]["delta"] += 1
            with self.assertRaisesRegex(ValueError, "Pair label"):
                validate(row)
        finally:
            experiment.configure(previous)


if __name__ == "__main__":
    unittest.main()
