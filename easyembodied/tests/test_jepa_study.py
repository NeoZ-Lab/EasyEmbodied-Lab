"""Independent V-JEPA study. Standard-library contracts plus optional sensor checks."""
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from easyembodied.jepa_study.audit import _branch
from easyembodied.jepa_study.design import (
    DEVELOPMENT, EARLY, HELD_OUT, REVERSED, SIZE, SPLITS, TICKS, VIEWS, digest, file_hash,
    pairs, plan, protocol, register, verify_data, verify_groups, views, write,
)
from easyembodied.jepa_study.probe import _bind, _take, controls, labels, predict, verify_fit
from easyembodied.jepa_study.report import PREDICTORS, paired_interval, panel


class Design(unittest.TestCase):
    def test_layouts_forces_and_time_windows(self):
        groups = [{seed for seed, _ in pairs(s)} for s in SPLITS]
        self.assertEqual([len(g) for g in groups], [80, 24, 48])
        self.assertEqual(len(set.union(*groups)), sum(map(len, groups)))
        self.assertFalse(set.union(*groups).intersection(plan()["development_only"]))
        self.assertEqual([len(pairs(s)) for s in SPLITS], [560, 168, 384])
        self.assertEqual(set(HELD_OUT) & set(DEVELOPMENT), {0., 1.06})
        self.assertEqual(views()["video"], EARLY)
        self.assertEqual(views()["last"], (60,) * 4)
        self.assertEqual(views(True)[REVERSED], EARLY[::-1])
        self.assertNotIn(REVERSED, views())
        self.assertEqual((plan()["fork"] - max(EARLY)) / plan()["hz"], .48)
        self.assertEqual(max(TICKS), plan()["fork"])

    def test_registration_cannot_be_replaced_and_test_needs_frozen_weights(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            register(root)
            with self.assertRaises(FileExistsError):
                register(root)
            with self.assertRaises(FileNotFoundError):
                verify_fit(root)
            with patch("easyembodied.jepa_study.design.EARLY", (10, 11, 12, 13)):
                with self.assertRaisesRegex(ValueError, "registration"):
                    protocol(root)

    def test_rejects_labels_in_test_observations(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            spec = register(root)
            obs = root / "test.npz"
            obs.write_bytes(b"opaque test observations")
            rows = [dict(seed=seed, force_N=force, family=str(seed), first_frame=str(seed))
                    for seed, force in pairs("test")]
            rows[-1]["outcomes"] = {}
            write(root / "test.json", dict(rows=rows, protocol=digest(spec),
                                           split="test", data=file_hash(obs)))
            with self.assertRaisesRegex(ValueError, "label visibility"):
                verify_data(root, "test")
            obs.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "Observation file"):
                verify_data(root, "test")

    def test_no_shared_reset_or_identical_early_clip_across_splits(self):
        a = dict(family="reset1", early_clip="rgb1")
        b = dict(family="reset2", early_clip="rgb2")
        verify_groups([dict(rows=[a]), dict(rows=[b])])
        for key in a:
            with self.assertRaisesRegex(ValueError, "multiple splits"):
                verify_groups([dict(rows=[a]), dict(rows=[dict(b, **{key: a[key]})])])

    def test_both_branches_must_use_the_committed_start(self):
        out = dict(start="match", final="c" * 64, end=80, seconds=3.2, ok=True)
        row = dict(start="match", outcomes=dict(reuse=out, inspect=out.copy()))
        _branch(row)
        row["outcomes"]["inspect"]["start"] = "other"
        with self.assertRaisesRegex(ValueError, "paired outcome"):
            _branch(row)


class Measures(unittest.TestCase):
    def test_group_resampling_includes_opposite_signs_together(self):
        spec = dict(draws=160, seed=55, percentiles=[2.5, 97.5])
        self.assertEqual(paired_interval([1, 2, 1, 2], [-1, 3, 1, -3], spec),
                         {"delta": 0., "ci95": [0., 0.]})
        with self.assertRaisesRegex(ValueError, "Unbalanced"):
            paired_interval([1, 1, 2], [.2, .3, .4], spec)

    def test_forecasting_failure_does_not_imply_the_scan_will_rescue(self):
        cases = []
        for i, (reuse, inspect) in enumerate(((True, True), (False, False), (False, True), (True, False))):
            row = dict(family="one", outcomes=dict(reuse=dict(ok=reuse), inspect=dict(ok=inspect)))
            probs = {k: [.5, .9, .8, .7][i] for k in PREDICTORS}
            probs["pixels"] = 0.
            pred = _bind([dict(start="s", sensors="h")], {k: [s] for k, s in probs.items()})[0]
            cases.append((row, pred))
        result = panel(cases, dict(draws=50, seed=1, percentiles=[2.5, 97.5]))
        video = result["methods"]["video"]
        self.assertEqual(labels([r for r, _ in cases]), [0., 1., 1., 0.])
        self.assertEqual((video["inspect"], video["rescue"], video["harm"], video["success"]),
                         (4, 1, 1, 2))
        self.assertAlmostEqual(video["brier"], (.25 + .01 + .04 + .49) / 4)
        delta = result["contrasts"]["video-pixels"]
        self.assertEqual((delta["changed"], delta["wins"], delta["losses"]), (4, 1, 1))
        self.assertEqual(delta["success"]["delta"], 0.)


@unittest.skipUnless(find_spec("numpy"), "NumPy needed for sensor and weight tests")
class Sensors(unittest.TestCase):
    def test_early_views_ignore_all_late_observations(self):
        import numpy as np

        rgb = np.zeros((1, len(TICKS), SIZE, SIZE, 3), np.uint8)
        xy = np.zeros((1, len(TICKS), 2), np.float32)
        rgb[0, TICKS.index(60)] = 127
        xy[0, TICKS.index(60)] = (.003, .004)
        a = controls(rgb, xy)
        self.assertAlmostEqual(float(a["depth"][0, 0]), 5., places=5)
        late = [TICKS.index(t) for t in TICKS if t not in EARLY]
        rgb[:, late] = 255
        xy[:, late] = 777.
        b = controls(rgb, xy)
        for k in a:
            np.testing.assert_array_equal(a[k], b[k])
        self.assertTrue((_take(rgb, views()["last"]) == 127).all())
        self.assertEqual(_take(rgb, views()["late"])[0, -1, 0, 0, 0], 255)

    def test_reverse_reuses_the_same_head_and_blocks_metadata(self):
        import numpy as np

        xs = {k: np.array([[.3]]) for k in (*VIEWS, REVERSED)}
        w = {k: np.array([2., 0.]) for k in VIEWS}
        w["prior"] = np.array([.6])
        scores = predict(xs, w)
        self.assertEqual(scores[REVERSED][0], scores["video"][0])
        with self.assertRaises(ValueError):
            predict(dict(xs, seed=np.ones((1, 1))), w)
        with self.assertRaises(ValueError):
            predict(xs, dict(w, reversed=w["video"]))


class Physics(unittest.TestCase):
    def test_rendering_preserves_the_physical_fork_and_test_has_no_labels(self):
        from panda_lab import assets
        if not all(find_spec(k) for k in ("numpy", "mujoco")):
            self.skipTest("NumPy and MuJoCo needed for the physical comparison")
        if not (assets.directory() / "panda.xml").is_file():
            self.skipTest("Panda assets missing")
        import numpy as np
        from easyembodied.config import Run
        from easyembodied.jepa_study.collect import _job
        from easyembodied.panda import Options, TASK, _trial
        from panda_lab import experiment

        previous = experiment.configure()
        try:
            cfg = Run(TASK, Options(prediction="off"), ("reuse", "inspect"), 7000, "cpu")
            original = _trial(cfg, "shift", 7000, 1.06)
            with patch.object(experiment, "branch", side_effect=AssertionError("Premature labels")):
                row, rgb, xy = _job((7000, 1.06, "test", None))
                self.assertNotIn("outcomes", row)
                with self.assertRaisesRegex(ValueError, "prefix"):
                    _job((7000, 1.06, "replay", dict(row, sensors="changed")))
            self.assertEqual(rgb.shape, (len(TICKS), SIZE, SIZE, 3))
            self.assertTrue(np.any(rgb[0] != rgb[TICKS.index(60)]))
            self.assertEqual(xy.shape, (len(TICKS), 2))
            measured = _job((7000, 1.06, "replay", row))
            for key in ("family", "start", "outcomes"):
                self.assertEqual(original[key], measured[key])
        finally:
            experiment.configure(previous)


if __name__ == "__main__":
    unittest.main()
