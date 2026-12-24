"""Core teaching, extension and causal integrity checks with no optional dependencies."""
from __future__ import annotations

from dataclasses import asdict
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from easyembodied.config import EXAMPLES, read_config, resolve
from easyembodied.records import compare, execute, save
from first_lab import evaluation as legacy
from first_lab.my_policy import choose


class LessonParity(unittest.TestCase):
    def test_all_cases_and_outcomes_match_the_existing_lesson(self):
        obs, choices, paths = legacy.run(choose)
        run = execute(resolve(read_config("lesson")))
        self.assertEqual([r["id"] for r in run["trials"]], list(legacy.IDS))
        self.assertEqual(len({r["family"] for r in run["trials"]}), 36)
        self.assertEqual(sum(len(r["outcomes"]) for r in run["trials"]), 276)
        for row in run["trials"]:
            key = row["id"]
            self.assertEqual(row["observation"], asdict(obs[key]))
            for name, info in row["decisions"].items():
                self.assertEqual(info["action"], choices[key][name])
            self.assertEqual({a: dict(ok=r["ok"], end_frame=r["end"])
                              for a, r in row["outcomes"].items()}, paths[key])
        methods = run["manifest"]["methods"]
        scores = compare(run["trials"], ["mixed", *[n for n in methods if n != "mixed"]])
        for group, legacy_scores in legacy.summarize(choices, paths).items():
            for method in methods:
                actual = scores[group][method]
                for k, v in legacy_scores[method].items():
                    if isinstance(v, float):
                        self.assertAlmostEqual(actual[k], v)
                    else:
                        self.assertEqual(actual[k], v)

    def test_plans_all_custom_actions_before_opening_labels(self):
        config = dict(read_config("lesson"), methods=["base", "mixed"])
        scheduled = []
        original = legacy.read_data

        def traced_read(name):
            if name == "outcomes.json":
                self.assertEqual(len(scheduled), 108)
            return original(name)

        def pick(obs):
            self.assertEqual(set(asdict(obs)), {"robot", "ratio", "gap_mm", "offset_mm",
                                                "with_jepa", "without_jepa"})
            scheduled.append(obs.robot)
            return "inspect" if obs.robot == "panda" else "align"

        from dataclasses import replace
        cfg = resolve(config, policy=EXAMPLES / "recheck.py")
        with patch.object(legacy, "read_data", traced_read), patch("first_lab.my_policy.choose",
                                                                  side_effect=AssertionError):
            run = execute(replace(cfg, choose=pick))
        self.assertEqual(run["metrics"]["shift"]["custom"]["successes"], 24)
        self.assertEqual(run["metrics"]["shift"]["mixed"]["successes"], 23)

    def test_invalid_action_aborts_before_outcomes(self):
        from dataclasses import replace
        cfg = resolve(dict(read_config("lesson"), methods=[]), policy=EXAMPLES / "recheck.py")
        with patch.object(legacy, "read_data", wraps=legacy.read_data) as calls:
            with self.assertRaisesRegex(ValueError, "Expected one of"):
                execute(replace(cfg, choose=lambda obs: "teleport"))
        calls.assert_called_once_with("inputs.json")


class Selection(unittest.TestCase):
    def test_all_shipped_bindings_preflight_without_upstream_packages(self):
        for name in ("lesson", "libero", "panda", "piano", EXAMPLES / "panda-off.json",
                     EXAMPLES / "panda-monitor.json", EXAMPLES / "panda-panel.json"):
            with self.subTest(name=name):
                resolve(read_config(name))
        for name, policy in (("lesson", "recheck"), ("panda", "recheck"), ("piano", "keys")):
            self.assertEqual(resolve(read_config(name), policy=EXAMPLES / (policy + ".py")).methods[-1],
                             "custom")

    def test_reject_incompatible_selections(self):
        for modifications in [dict(seed=False), dict(device="cuda"), dict(task="bad.name"),
                              dict(extra={"path": "/tmp"}), dict(methods=["base", "base"]),
                              dict(methods=["geometry"]), dict(parameters={"case": "shift-X"}),
                              dict(methods=["not-here"]), dict(parameters={"api_key": "never"})]:
            with self.subTest(keys=list(modifications)), self.assertRaises(ValueError):
                resolve(dict(read_config("lesson"), **modifications))
        for mode in ("off", "monitor"):
            raw = read_config(EXAMPLES / f"panda-{mode}.json")
            with self.assertRaisesRegex(ValueError, "Missing observations"):
                resolve(raw, policy=EXAMPLES / "recheck.py")
            with self.assertRaisesRegex(ValueError, "prediction=control"):
                resolve(dict(raw, methods=["mixed"]))
        with self.assertRaisesRegex(ValueError, "key.intent5"):
            resolve(read_config("piano"), policy=EXAMPLES / "recheck.py")
        with self.assertRaisesRegex(ValueError, "native framework"):
            resolve(read_config("libero"), policy=EXAMPLES / "keys.py")

    def test_rapid_edit_uses_exact_bytes_and_resets_state(self):
        with TemporaryDirectory() as d:
            candidate = Path(d) / "agent.py"
            candidate.write_text('PORTS=("grasp.choice",)\nHZ=25\ndef choose(obs): return "reuse"\n')
            with self.assertRaisesRegex(ValueError, "frequency"):
                resolve(read_config("lesson"), policy=candidate)
            src = ('PORTS=("grasp.choice",)\n'
                   'def reset():\n    global called\n    called=False\n'
                   'def choose(obs):\n    global called\n    assert not called\n    called=True\n'
                   '    return "reuse" if obs.robot=="panda" else "lift"\n')
            records = []
            for body in (src, src.replace("lift", "hold")):
                candidate.write_text(body)
                cfg = resolve(dict(read_config("lesson"), methods=["base"]), policy=candidate)
                records.append(execute(cfg))
            for key in ("policy_sha256", "paired_sha256"):
                self.assertNotEqual(records[0]["manifest"][key], records[1]["manifest"][key])

    def test_json_guard_and_output(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            conf = root / "lesson.json"
            for raw in ('{"seed":1,"seed":2}', '{"n":NaN}', '{"n":1e400}', '[]'):
                conf.write_text(raw)
                with self.assertRaises(ValueError):
                    read_config(conf)
            cfg = resolve(dict(read_config("lesson"), parameters={"case": "shift-447"}))
            run = execute(cfg)
            self.assertEqual(run["manifest"]["paired_sha256"], execute(cfg)["manifest"]["paired_sha256"])
            run["evidence"]["untrusted"] = "</script><script>bad()</script>"
            page = save(run, root / "report", "zh")
            self.assertNotIn("<script>bad()", page.read_text())
            self.assertNotIn("__EVIDENCE__", page.read_text())
            self.assertEqual(json.loads((page.parent / "run.json").read_text())["evidence"], run["evidence"])
            with self.assertRaises(FileExistsError):
                save(run, root / "report")
            self.assertEqual(resolve(read_config(page.parent / "config.json")).parameters, cfg.parameters)

    def test_standalone_cli_in_an_empty_environment(self):
        with TemporaryDirectory() as d:
            p = subprocess.run([sys.executable, "-B", "-E", "-S", "-m", "easyembodied", "lesson",
                                "--methods", "base,mixed", "--policy", "examples/recheck.py", "--json"],
                               cwd=EXAMPLES.parent, env={"HOME": d}, check=True,
                               capture_output=True, encoding="utf-8")
            result = json.loads(p.stdout)
            self.assertEqual(len(result["trials"]), 108)
            self.assertEqual(set(result["manifest"]["versions"]), {"python", "machine", "platform"})
            self.assertEqual(list(Path(d).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
