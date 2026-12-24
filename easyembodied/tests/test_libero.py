"""Trace checks use small unit fixtures. Run tools/check_libero.py on real native rollouts."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from easyembodied.config import read_config, resolve
from easyembodied.records import paired_digest
from easyembodied.resources import PINS, _verify_assets
from tools.check_libero import check_frame, compare_repeat, load_stats


class LiberoSelection(unittest.TestCase):
    def test_invalid_experiments_fail_before_model_imports(self):
        for key, value in (("model", "unknown"), ("suite", "other"), ("episodes", 51),
                           ("episodes", True), ("task_id", 10), ("dataset_frame", 214),
                           ("threads", 0), ("max_steps", False), ("max_steps", -1)):
            config = read_config("libero")
            config["parameters"][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                resolve(config)
        config = read_config("libero")
        config["parameters"].update(dataset_frame=213, max_steps=None, task_id=9, episodes=2)
        self.assertEqual(resolve(config).task.hz, 20)
        with self.assertRaisesRegex(ValueError, "seeds"):
            resolve(dict(config, seed=2**31-1))

    def test_partial_or_modified_external_data_rejected(self):
        self.assertEqual(len(PINS["dataset"]["files"]), 7)
        with TemporaryDirectory() as root:
            stats = Path(root) / "stats.json"
            stats.write_text("{}")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                load_stats(stats)
            with self.assertRaisesRegex(ValueError, "assets differ"):
                _verify_assets(Path(root))

    def test_terminal_frame_and_normalization(self):
        obs = dict(tick=0, state=[1.] * 8, images=["data:image/jpeg;base64,AA=="] * 2,
                   image_sha256=["f" * 64] * 2)
        s = {"observation.state": dict(mean=[1.] * 8, std=[0.5] * 8),
             "action": dict(mean=[0.] * 7, std=[2.] * 7)}
        check_frame(obs, "terminal", s, {}, target=None)
        command = dict(obs, normalized_state=[0.] * 8, latency_ms=2,
                       model_action=[0.5] * 7, action=[1.] * 7)
        errors = {}
        check_frame(command, "step", s, errors)
        self.assertEqual(errors, {"observation.state": 0., "action": 0.})
        with self.assertRaisesRegex(ValueError, "terminal action"):
            check_frame(command, "terminal", s, {}, target=None)
        with self.assertRaisesRegex(ValueError, "inverse transform"):
            check_frame(dict(command, action=command["model_action"]), "step", s, {})

    def test_compare_checks_interior_frames_separately_from_digest(self):
        row = dict(id="fixture", tick=0, observation={}, decisions={"smolvla": dict(action="smolvla")},
                   streams={"smolvla": [dict(tick=0, action=[0], latency_ms=3), dict(tick=1, state=[0])]},
                   outcomes={"smolvla": dict(ok=True, end=1)})
        a = dict(manifest=dict(config={}, paired_sha256=paired_digest([row])),
                 trials=[row], evidence=dict(dataset=dict(latency_ms=6)))
        b = deepcopy(a)
        frames = b["trials"][0]["streams"]["smolvla"]
        frames[0]["latency_ms"] += 10
        compare_repeat(a, b)
        frames[1]["state"] = [1]
        self.assertEqual(paired_digest(a["trials"]), paired_digest(b["trials"]))
        with self.assertRaisesRegex(ValueError, "step 1"):
            compare_repeat(a, b)


if __name__ == "__main__":
    unittest.main()
