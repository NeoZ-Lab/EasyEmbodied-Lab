"""Run explicitly with python -B -m unittest examples.tray_shift.test_simulation after fetch."""

import unittest
from unittest.mock import patch

import mujoco as mj
import numpy as np

from . import assets
from . import simulation as experiment


class TrayShift(unittest.TestCase):
    def test_forces_and_forks(self):
        for arm, source in (("panda", assets.panda), ("rebot", assets)):
            source.verify(source.directory())
            model = experiment.scene(arm, source.directory())
            with self.subTest(arm=arm):
                self.assertEqual(model.joint("cup_free").type[0], mj.mjtJoint.mjJNT_FREE)
                self.assertEqual(model.actuator_trnid.shape[0], 8)
                # A gripper tendon is allowed. No constraints tie the cup to the arm.
                self.assertNotIn(mj.mjtEq.mjEQ_WELD, model.eq_type)
                self.assertNotIn(mj.mjtEq.mjEQ_CONNECT, model.eq_type)
                self.assertTrue(model.geom("tray_top").contype[0])
                self.assertTrue(model.geom("foot").contype[0])
                with self.assertRaises(ValueError):
                    experiment.run(model, arm, 0.1)

            for travel in (-0.034, 0.0, 0.034):
                with self.subTest(arm=arm, shift=travel):
                    with patch.object(experiment, "scan", wraps=experiment.scan) as sensor:
                        results = experiment.run(model, arm, travel)
                    self.assertEqual(sensor.call_count, 2)
                    a, b = results["reuse"], results["rescan"]
                    self.assertEqual(a["start"], b["start"])
                    before = experiment.DECISION + 1
                    self.assertEqual(a["frames"][:before], b["frames"][:before])
                    self.assertAlmostEqual(a["target_mm"], 0.0, delta=0.5)
                    self.assertAlmostEqual(b["target_mm"], 1000 * travel, delta=0.6)
                    self.assertEqual(a["held"], travel == 0)
                    self.assertEqual(a["placed"], travel == 0)
                    self.assertTrue(b["held"] and b["placed"])
                    if travel == 0.0:
                        self.assertEqual(a["frames"], b["frames"])
                    else:
                        self.assertLess(a["peak_lift_mm"], 5)
                    self.assertGreater(b["peak_lift_mm"], 140)
                    self.assertGreater(b["frames"][-1]["coaster_n"], 0.9)
                    for run in results.values():
                        frames = run["frames"]
                        self.assertEqual(len(frames), experiment.END + 1)
                        self.assertEqual(frames[-1]["t"], 10.0)
                        self.assertEqual(
                            [r["t"] for r in frames],
                            [i / experiment.FPS for i in range(experiment.END + 1)],
                        )
                        self.assertTrue(np.isfinite([r["qpos"] for r in frames]).all())
                        self.assertTrue(all(0 <= r["contacts"] <= 2 for r in frames))
                        self.assertFalse(any(r["contacts"] for r in frames[:before]))
