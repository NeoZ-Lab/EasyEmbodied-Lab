"""Forecast contracts. No GPU, checkpoints, MuJoCo or assets needed."""
from importlib.util import find_spec
import unittest

from easyembodied.jepa_forecast.model import (
    END, FACTOR, LINER, METHODS, SCALE, SEEDS, TRAINED, depth_controls, development,
    fit_view, pairs, predict_rgb, rgb_controls, target,
)
from easyembodied.jepa_forecast.report import hard_cases, score
from easyembodied.jepa_study.design import EARLY, RIDGES, SIZE, SPLITS, TICKS


class Design(unittest.TestCase):
    def test_disjoint_resets_and_forecast_horizon(self):
        self.assertEqual(len(SEEDS), 40)
        self.assertEqual(len(pairs()), 320)
        self.assertEqual(len(set(pairs())), 320)
        for lo, hi in SPLITS.values():
            self.assertTrue(set(SEEDS).isdisjoint(range(lo, hi)))
        self.assertEqual(EARLY, (51, 54, 57, 60))
        self.assertEqual((END - max(EARLY)) / 25, .48)
        self.assertEqual(FACTOR, 12 / 9)
        self.assertEqual(len(TRAINED) * len(RIDGES), 35)

    def test_no_old_heldout_data_in_development(self):
        if find_spec("numpy"):
            with self.assertRaisesRegex(ValueError, "development"):
                development(None, "test")
        self.assertEqual(TRAINED, ("video", "last", "pixels", "track", "depth"))
        self.assertNotIn("late", METHODS)


@unittest.skipUnless(find_spec("numpy"), "NumPy required for numerical checks")
class Inputs(unittest.TestCase):
    def test_time_and_units_use_the_two_required_ticks(self):
        import numpy as np

        track = np.full((1, len(TICKS), 2), -5.)
        track[0, TICKS.index(60)] = [.51, .207]
        track[0, TICKS.index(72)] = [.50, .210]
        np.testing.assert_allclose(target(track), [[-10., 3.]])
        with self.assertRaises(ValueError):
            target(track[:, :4])

    def test_colour_tracker_orientation_and_no_future_frame(self):
        import numpy as np

        rgb = np.zeros((1, 4, SIZE, SIZE, 3), np.uint8)
        for k in range(4):
            rgb[0, k, 50 - k, 40 + k] = LINER
        features = rgb_controls(rgb)
        np.testing.assert_allclose(features["rgb_cv"], [[4 * SCALE] * 2])
        np.testing.assert_allclose(features["track"][0, :6], np.repeat([1, 2, 3], 2) * SCALE)
        with self.assertRaises(ValueError):
            rgb_controls(np.concatenate((rgb, rgb[:, :1]), axis=1))
        with self.assertRaises(ValueError):
            rgb_controls(np.zeros_like(rgb))

    def test_depth_velocity_and_rgb_sensor_boundary(self):
        import numpy as np

        x = np.array([[[0., 0.], [.001, -.001], [.002, -.002], [.003, -.003]]])
        np.testing.assert_allclose(depth_controls(x)["depth_cv"], [[4., -4.]])
        with self.assertRaises(ValueError):
            depth_controls(np.concatenate([x, x], axis=1))
        with self.assertRaisesRegex(ValueError, "RGB forecaster"):
            predict_rgb(dict(depth=x), {})

    def test_ridge_dual_primal_and_unpenalized_intercept(self):
        import numpy as np

        a = np.arange(8).reshape(-1, 1)
        y = np.column_stack((a, -a)).astype(float)
        for x in (a, np.tile(a, (1, 10))):
            head, selection = fit_view(x, y, x, y)
            self.assertEqual(selection["ridge"], min(RIDGES))
            np.testing.assert_allclose(x @ head[:-1] + head[-1], y, atol=.001)
            _, stats = fit_view(x, y * 0 + 3., x, y * 0 + 3.)
            self.assertEqual(stats["ridge"], max(RIDGES))

    def test_euclidean_errors_and_layout_resampling(self):
        import numpy as np

        rows = [dict(family=seed, seed=seed, force_N=force) for seed in (1, 2) for force in (0, 1)]
        y = np.zeros((4, 2))
        p = {name: y.copy() for name in METHODS}
        p["video"][[0, 2]] = [3, 4]
        block = score(rows, y, p, dict(draws=50, seed=1, percentiles=[2.5, 97.5]))
        self.assertEqual(block["methods"]["video"]["mean_mm"], 2.5)
        self.assertEqual(block["video_minus_mm"]["pixels"]["ci95"], [2.5, 2.5])
        self.assertEqual([r["seed"] for r in hard_cases(rows, y, p)], [1, 2])


if __name__ == "__main__":
    unittest.main()
