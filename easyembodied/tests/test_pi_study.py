"""Matched native policy comparison. No model or GPU needed."""
from copy import deepcopy
from hashlib import sha256
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from easyembodied.pi_study.run import CONDITIONS, MODELS, SEEDS, TASKS, jobs, write
from easyembodied.pi_study.report import (
    _actions, _contrasts, _occlusion, _runtime, _same_start, _verified_weights, paired,
)


class Panel(unittest.TestCase):
    def test_paired_counts_keep_all_ties_and_opposite_outcomes(self):
        data = paired([False, True, True, False, False], [True, False, True, False, True])
        self.assertEqual(data, dict(n=5, first=2, second=3, wins=2, losses=1, both=1, neither=1))
        for a, b in (([], []), ([True], [])):
            with self.assertRaises(ValueError):
                paired(a, b)

    def test_pairing_uses_keys_even_if_one_model_arrives_in_reverse(self):
        grid = [(t, s, c) for t in TASKS for s in SEEDS for c in CONDITIONS]
        results = {(p, t, seed, c): dict(item=dict(success=(t == 4 and seed == 42)))
                   for p in MODELS for t, seed, c in (grid if p == MODELS[0] else reversed(grid))}
        contrasts = _contrasts(results)
        self.assertEqual(contrasts["all-all"], dict(n=12, first=2, second=2, wins=0, losses=0,
                                                   both=2, neither=10))
        self.assertEqual(contrasts["4-none"]["n"], 3)
        self.assertEqual(contrasts["all-occlude"]["n"], 6)
        del results[MODELS[1], 4, 42, "none"]
        with self.assertRaises(KeyError):
            _contrasts(results)

    def test_local_release_digest_detects_equal_size_change(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "inference").mkdir()
            data = b"release"
            info = {}
            for name in MODELS:
                model = root / "models" / name
                model.mkdir(parents=True)
                (model / "weights").write_bytes(data)
                info[name] = dict(repo="test", revision="1", files=dict(weights=[len(data), sha256(data).hexdigest()]))
            write(root / "inference" / "weights.json", info)
            with patch("paths.CODE", root), patch("paths.DATA", root):
                self.assertEqual(_verified_weights()[MODELS[0]]["bytes"], len(data))
                (model / "weights").write_bytes(data[::-1])
                with self.assertRaisesRegex(ValueError, "Unexpected artifact"):
                    _verified_weights()

    @unittest.skipUnless(find_spec("numpy") and find_spec("PIL"), "Native worker packages absent")
    def test_worker_grid_disables_intervention_and_preview(self):
        for p in MODELS:
            batch = jobs(p, 3)
            self.assertEqual([(j.task, j.seed, j.fault) for j in batch],
                             [(t, s, c) for t in (4, 5) for s in (42, 43, 44) for c in ("none", "occlude")])
            self.assertTrue(all(j.policy == p and j.monitor == "off" and j.calibration == "none"
                                and j.gpu == "3" and not j.preview and j.fault_at == j.fault_steps == 20
                                and j.episodes == 1 and not j.fork_at and j.noise == 2441 for j in batch))


@unittest.skipUnless(find_spec("numpy"), "Native array support absent")
class Inputs(unittest.TestCase):
    def pair(self):
        import numpy as np

        def obs(key):
            return dict(front=np.zeros((10, 10, 3), dtype=np.uint8), wrist=np.ones((10, 10, 3), dtype=np.uint8),
                        key=key, state=np.arange(8), signature="same")

        a = dict(keys=[1, 2], inputs={0: obs(1), 20: obs(2)}, prompt="place bowl", history=["same"],
                 action_at_start=[0.] * 7, features=dict(actions=np.zeros((2, 10, 7)),
                 z=np.array([[1., 0.], [1., 0.]]), q=np.empty((2, 0))))
        b = deepcopy(a)
        b["inputs"][20]["front"][2:8, 2:8] = 80
        b["features"]["actions"][1, :5, :3] = .5
        b["features"]["z"][1] = [0., 1.]
        return a, b

    def test_mask_queued_commands_and_readout(self):
        a, b = self.pair()
        self.assertEqual(_occlusion(a, b), dict(changed=True, xyz_rms=.5, grip_flips=0, z_cosine_distance=1.))
        for x in a, b:
            x["features"]["q"] = x["features"]["z"]
        self.assertEqual(_occlusion(a, b)["q_cosine_distance"], 1.)
        b["features"]["actions"][0, 5:] = 1.
        self.assertFalse(_actions(a, b, 0)["changed"])
        b["features"]["actions"][0, 0, 6] = 1.
        self.assertEqual(_actions(a, b, 0)["grip_flips"], 1)

    def test_matching_starts_require_images_instruction_and_all_shared_keys(self):
        a, b = self.pair()
        _same_start(a, dict(b, keys=[1, 2, 3]))
        for bad in (dict(b, prompt="different"), dict(b, keys=[1, 3])):
            with self.assertRaises(ValueError):
                _same_start(a, bad)
        b["inputs"][0]["wrist"][0, 0] = 0
        with self.assertRaises(ValueError):
            _same_start(a, b)

    def test_different_history_or_additional_camera_change_is_rejected(self):
        a, b = self.pair()
        for bad in (dict(b, history=["different"]), dict(b, action_at_start=[1.] * 7)):
            with self.assertRaises(ValueError):
                _occlusion(a, bad)
        for image in ("front", "wrist"):
            bad = deepcopy(b)
            bad["inputs"][20][image][0, 0] = 17
            with self.assertRaises(ValueError):
                _occlusion(a, bad)

    def test_warm_timing_excludes_only_the_first_call_per_service(self):
        case = dict(model={"model": "pi05"}, times=[999, 2], item=dict(steps=7, clipped_components=1, peak_mib=2))
        data = _runtime([case, dict(case, times=[3, 4])])
        self.assertEqual((data["first_ms"], data["warm_median_ms"]), (999, 3))
        self.assertEqual((data["frames"], data["calls"], data["proposed_components"]), (16, 4, 280))


if __name__ == "__main__":
    unittest.main()
