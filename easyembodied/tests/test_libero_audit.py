"""Exercise the offline LIBERO audit with synthetic two-step episodes."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from easyembodied.config import read_config
from easyembodied.records import compare, digest, paired_digest
from easyembodied.resources import PINS
from tools.check_libero import audit, main


def fixture(short=False):
    config = read_config("libero")
    config["parameters"].update(episodes=2, max_steps=2 if short else None)
    sensors = dict(state=[0.] * 8, images=["data:image/jpeg;base64,AA=="] * 2,
                   image_sha256=[digest("scene"), digest("wrist")])
    model = dict(normalized_state=[0.] * 8, model_action=[0.] * 7, latency_ms=1.)
    sample = dict(**sensors, **model, repo_id="lerobot/libero", episode=0, frame=0, frames=214,
                  total_episodes=1693, fps=10, task="move mug", source="inference",
                  prediction=[0.] * 7, action=[1.] * 7)
    trials = []
    for i in range(2):
        ok = i == 0 or not short
        obs = dict(sensors, state=[float(i)] * 8)
        # One command exceeds two bounds. The queued command sits on the boundary.
        actions = [[0., 0., 1.1, 0., 0., 0., -1.1], [1.] * 7]
        frames = [dict(**obs, **model, tick=t, action=action, source="queue" if t else "inference",
                       reward=float(ok and t == 1), terminated=ok and t == 1, truncated=False)
                  for t, action in enumerate(actions)]
        frames.append(dict(obs, tick=2))
        out = dict(ok=ok, end=2, seconds=0.1, reward=float(ok), failure=None if ok else "short_test",
                   final=digest(frames[-1]), model_calls=1, latency_ms=1., action_sha256=digest(actions))
        choice = dict(action="smolvla", source="smolvla", reason="rollout")
        trials.append(dict(id=f"libero_spatial-0-{i}", group="libero_spatial-0", tick=0,
                           seed=42 + i, reset_index=i, start=digest(obs["state"] + obs["image_sha256"]),
                           observation=dict(obs, task="move bowl"), decisions={"smolvla": choice},
                           outcomes={"smolvla": out}, streams={"smolvla": frames}))
    # LeRobot's Wilson bounds for 1/2 and 2/2, independent of the audit's implementation.
    bounds = [9.453120573423075, 90.54687942657694] if short else [34.23802275066532, 100.]
    rate = 0.5 if short else 1.
    native = dict(n_episodes=2, n_success=1 if short else 2, pc_success=100 * rate,
                  pc_success_ci95=bounds, avg_sum_reward=rate, avg_max_reward=rate, eval_s=2., eval_ep_s=1.)
    pins = {k: {p: v for p, v in pin.items() if p != "files"} for k, pin in PINS.items()}
    evidence = dict(native=native, dataset=sample, upstream=pins, pinned_sha256=digest(PINS),
                    origin="libero", models={"SmolVLA": "live"}, hz=20, parameters=450046176,
                    control_mode="relative", renderer="egl", reset="fixed", native_horizon=280,
                    scope="short_test" if short else "native", load_s=1., chunk_size=50,
                    n_action_steps=10, denoising_steps=10, rename_map={
                        "observation.images.image": "observation.images.camera1",
                        "observation.images.image2": "observation.images.camera2"})
    sources = {name: digest(name) for name in ("__main__.py", "config.py", "records.py", "libero.py",
                                              "smolvla.py", "resources.py")}
    versions = {"hf-libero": "0.1.6", "python": "3.12.3", "platform": "Linux", "machine": "x86_64",
                "lerobot": "0.7.1", "torch": "2.12.1+cpu", "torchvision": "0.27.1+cpu",
                "mujoco": "3.3.7", "numpy": "2.2.6", "robosuite": "1.4.0", "gymnasium": "1.4.0",
                "transformers": "5.22.2", "datasets": "5.2.0"}
    manifest = dict(schema=1, author="ZZH", config=config, backend="lerobot.eval_policy", hz=20,
                    port="libero.relative7", methods=["smolvla"], sources=sources, versions=versions,
                    policy_sha256=None, adapter_sha256=None, wall_s=4., runner_sha256=digest(sources),
                    paired_sha256=paired_digest(trials))
    return dict(manifest=manifest, evidence=evidence, trials=trials, metrics=compare(trials, ["smolvla"]))


class LiberoAudit(unittest.TestCase):
    def test_native_commands(self):
        report = audit(fixture())
        self.assertEqual((report["successes"], report["model_calls"], report["queued"]), (2, 2, 2))
        self.assertEqual(report["outside_unit_box"], 2)
        self.assertEqual(report["outside_by_axis"], [0, 0, 2, 0, 0, 0, 2])

    def test_short_cap_does_not_set_native_truncation(self):
        run = fixture(short=True)
        with self.assertRaisesRegex(ValueError, "--allow-short"):
            audit(run)
        self.assertEqual(audit(run, allow_short=True)["successes"], 1)
        run["trials"][1]["streams"]["smolvla"][-2]["truncated"] = True
        with self.assertRaisesRegex(ValueError, "native outcome"):
            audit(run, allow_short=True)

    @patch("tools.check_libero.load_stats", return_value=None)
    def test_repeat_requires_a_separate_execution(self, _stats):
        run = fixture()
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            actual, duplicate = folder / "run.json", folder / "copy.json"
            actual.write_text(json.dumps(run))
            duplicate.write_text(json.dumps(run, indent=2))
            for other, message in ((actual, "same file"), (duplicate, "Identical records")):
                errors = StringIO()
                with self.subTest(other=other.name), redirect_stderr(errors), self.assertRaises(SystemExit):
                    main([str(folder), "--repeat", str(other)])
                self.assertIn(message, errors.getvalue())
            run["manifest"]["wall_s"] += 0.5
            sources = run["manifest"]["sources"]
            sources["records.py"] = digest("revised")
            run["manifest"]["runner_sha256"] = digest(sources)
            duplicate.write_text(json.dumps(run))
            result = StringIO()
            with redirect_stdout(result):
                main([str(folder), "--repeat", str(duplicate)])
            self.assertEqual(json.loads(result.getvalue())["changed_runner_files"], ["records.py"])

    def test_missing_metadata(self):
        run = fixture()
        e = run["evidence"]
        for obj, key in ((run["trials"][1], "reset_index"), (e, "scope"), (e, "reset"), (e, "renderer")):
            with self.subTest(key=key), patch.dict(obj), self.assertRaises(ValueError):
                del obj[key]
                audit(run)

    def test_inconsistent_metadata(self):
        run = fixture()
        m, e, row = run["manifest"], run["evidence"], run["trials"][1]
        for obj, key, bad in ((m, "schema", 99), (m, "runner_sha256", "0" * 64),
                              (row, "reset_index", True), (row["observation"], "task", "move mug"),
                              (e["native"], "pc_success_ci95", [0., 100.])):
            with self.subTest(key=key), patch.dict(obj, {key: bad}), self.assertRaises(ValueError):
                audit(run)
        versions = m["versions"]
        for name in sorted(versions.keys() - {"python", "machine", "platform"}):
            with self.subTest(name=name), patch.dict(versions, {name: "0.0"}), self.assertRaises(ValueError):
                audit(run)

    def test_rehashing_incomplete_sources_does_not_make_them_valid(self):
        run = fixture()
        m = run["manifest"]
        del m["sources"]["smolvla.py"]
        m["runner_sha256"] = digest(m["sources"])
        with self.assertRaises(ValueError):
            audit(run)


if __name__ == "__main__":
    unittest.main()
