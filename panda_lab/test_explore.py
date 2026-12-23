"""Coverage for custom tray forces, shared snapshots and offline report generation."""
from contextlib import redirect_stderr, redirect_stdout
from importlib.util import find_spec
import io
import json
import math
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from panda_lab import assets, explore

HAS_SIM = all(find_spec(name) is not None for name in ("numpy", "mujoco"))


class CLI(unittest.TestCase):
    def rejected(self, *args):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
            explore.main(list(args))
        self.assertEqual(exc.exception.code, 2)

    def test_input_limits(self):
        explore.validate(0, [0])
        explore.validate(99999, [1.5] * 9)
        with patch.object(assets, "verify", side_effect=AssertionError("invalid parameters reached simulation")):
            for seed in ("-1", "100000", "1.5"):
                self.rejected("--json", "--seed", seed)
            for force in ("-0.01", "1.5001", "NaN", "inf", "1e500"):
                self.rejected("--json", "--forces", force)
            self.rejected("--json", "--forces")
            self.rejected("--json", "--forces", *(["1"] * 10))
            self.rejected("--json", "--out", "trial.html")

    def test_json_does_not_load_renderer(self):
        record = {"schema": 1, "seed": 19, "cases": []}
        with patch.object(explore, "explore", return_value=record) as run, \
                patch.dict(sys.modules, {"panda_lab.report": None}), redirect_stdout(io.StringIO()) as out:
            self.assertEqual(explore.main(["--json"]), 0)
        run.assert_called_once_with(19, (0.0, 0.5, 1.06))
        self.assertEqual(json.loads(out.getvalue()), record)

    def test_exclusive_html_output(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(explore, "explore", return_value={"cases": []}) as run:
            output = Path(tmp) / "example.html"
            args = ["--out", str(output)]
            renderer = SimpleNamespace(render=lambda report: "<html>test</html>")
            with patch.dict(sys.modules, {"panda_lab.report": renderer}), redirect_stdout(io.StringIO()):
                self.assertEqual(explore.main(args), 0)
            self.rejected(*args)
            run.assert_called_once()
            self.assertEqual(output.read_text(encoding="utf-8"), "<html>test</html>")
            # A file created after argument parsing must be protected too.
            other = Path(tmp) / "race.html"
            def concurrent_writer(report):
                other.write_text("keep", encoding="utf-8")
                return "new"

            renderer.render = concurrent_writer
            with patch.dict(sys.modules, {"panda_lab.report": renderer}):
                self.rejected("--out", str(other))
            self.assertEqual(other.read_text(encoding="utf-8"), "keep")


@unittest.skipUnless(HAS_SIM and (assets.directory() / "panda.xml").is_file(),
                     "Install panda_lab/requirements.txt and fetch the Panda model")
class RealPhysics(unittest.TestCase):
    def test_original_endpoints_and_force_schedule(self):
        from panda_lab import experiment
        results = explore.explore(1, [0.0, 1.06, 0.5])["cases"]
        # Reusing the seed and the shift condition must not reuse another observation's vote.
        self.assertFalse(results[2]["matched"])
        self.assertNotIn("votes", results[2])
        previous = experiment.configure()
        self.addCleanup(experiment.configure, previous)
        for custom, key in zip(results[:2], ("normal-1", "shift-1")):
            baseline = experiment.simulate(key)
            for name, value in baseline.items():
                if name != "paths":
                    self.assertEqual(custom[name], value, name)
            for action, path in baseline["paths"].items():
                for name, value in path.items():
                    self.assertEqual(custom["paths"][action][name], value, name)
            origin, _ = experiment.fork(key)
            world = origin.restore()
            first = custom["paths"]["reuse"]["frames"][0]
            pose = []
            for name in ("cup", "hand", "door_block", "tray"):
                i = world.m.body(name).id
                pose.extend([*world.d.xpos[i], *world.d.xquat[i]])
            self.assertEqual(first["pose"], [round(float(v), 6) for v in pose])
            self.assertAlmostEqual(first["gap"], float(sum(world.d.qpos[7:9])), places=5)
            self.assertEqual([round(min(6.0, r), 3) for r in custom["history"]],
                             list(world.monitor.recent)[-19:])

        class RecordPulse(explore.tray_world(0.75)):
            def forces(self):
                super().forces()
                dof = self.m.joint("tray_y").dofadr[0]
                value = self.d.qfrc_applied[dof]
                if value:
                    pulse.append((self.frame, float(value)))

        for seed, sign in ((0, 1), (1, -1)):
            pulse = []
            experiment.fork(f"shift-{seed}", world_factory=RecordPulse)
            self.assertEqual(len(pulse), 10)
            first = pulse[0][0]
            self.assertEqual(pulse, [(i, sign * 0.75) for i in range(first, first + 10)])

    def test_unseen_seed_and_frame_contract(self):
        read = Path.read_text

        def no_labels(path, *args, **kwargs):
            if path.name == "reference.json":
                raise AssertionError("The sweep must not consult expected outcomes")
            return read(path, *args, **kwargs)

        with patch.object(Path, "read_text", no_labels), patch.object(assets, "urlopen") as network:
            result = explore.explore()
            network.assert_not_called()
        self.assertEqual((result["schema"], result["seed"]), (1, 19))
        self.assertEqual([c["force"] for c in result["cases"]], [0.0, 0.5, 1.06])
        for case in result["cases"]:
            self.assertFalse(case["matched"])
            self.assertNotIn("votes", case)
            self.assertNotIn("scores", case)
            self.assertEqual(case["reason"], "unmatched")
            self.assertEqual(case["mixed"], case["jepa"])
            self.assertEqual(case["frame"], 72)
            self.assertEqual(len(case["history"]), 19)
            self.assertEqual(case["peak"], max(case["history"]))
            self.assertEqual(case["prompt_peak"], round(min(6, case["peak"]), 3))
            paths = case["paths"]
            self.assertEqual(paths["reuse"]["frames"][0], paths["inspect"]["frames"][0])
            for path in paths.values():
                self.assertEqual(path["start"], case["start"])
                self.assertEqual([x["f"] for x in path["frames"]], list(range(72, path["end"] + 1)))
                for frame in path["frames"]:
                    self.assertTrue(math.isfinite(frame["gap"]))
                    self.assertEqual(len(frame["pose"]), 28)
                    for start in range(0, 28, 7):
                        quat = frame["pose"][start+3:start+7]
                        self.assertAlmostEqual(math.hypot(*quat), 1, places=5)
        stable, slight, strong = result["cases"]
        self.assertEqual(stable["jepa"], "reuse")
        self.assertTrue(slight["paths"]["reuse"]["ok"])
        self.assertGreater(strong["peak"], 6)
        self.assertFalse(strong["paths"]["reuse"]["ok"])
        self.assertTrue(strong["paths"]["inspect"]["ok"])


if __name__ == "__main__":
    unittest.main()
