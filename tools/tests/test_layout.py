"""Layout and source identity checks that work in a downloaded ZIP. Author ZZH."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from paths import CODE
from paths import legacy


class ProjectLayout(unittest.TestCase):
    def test_data_root_is_independent_of_package_and_cwd(self):
        root = Path(__file__).resolve().parents[2]
        self.assertEqual(CODE, root)
        with tempfile.TemporaryDirectory() as temp:
            for setting in (None, Path(temp) / "user data"):
                env = os.environ.copy()
                env.pop("EMBODIED_DATA", None)
                if setting:
                    env["EMBODIED_DATA"] = str(setting)
                env["PYTHONPATH"] = str(root)
                output = subprocess.check_output(
                    [sys.executable, "-B", "-S", "-c",
                     "import paths; print(paths.CODE); print(paths.DATA); print(paths.EPISODES)"],
                    env=env, cwd=temp, text=True)
                data = setting or root / "data"
                self.assertEqual(output.splitlines(), list(map(str, [root, data, data / "episodes"])))

    def test_video_player_resolves_all_clips_and_previews_locally(self):
        player = CODE / "demo/videos.html"
        html = player.read_text(encoding="utf-8")
        prefix = re.search(r"const path = film => '([^']+)'", html)[1]
        names = re.findall(r"file:'([^']+)'", html)
        self.assertEqual(names[0], "panda-rebot")
        self.assertCountEqual(names, ["panda-rebot", "g1-refraction", "g1-four-octaves",
                                     "go2-g1-gate", "g1-grip-check", "g1-cup-recovery", "panda-kitchen"])
        for name in names:
            for ext in (".mp4", ".webp", "-zh.webp"):
                path = (player.parent / prefix / (name + ext)).resolve()
                self.assertEqual(path.parent, CODE / "docs/media/videos")
                self.assertTrue(path.is_file())
        for ref in re.findall(r'(?:href|src)="([^"]+)"', html):
            if not ref.startswith(("data:", "#")):
                self.assertTrue((player.parent / ref).is_file(), ref)
        for doc, preview in (("README.md", "panda-rebot.webp"), ("README.zh-CN.md", "panda-rebot-zh.webp")):
            body = (CODE / doc).read_text(encoding="utf-8")
            self.assertIn("(demo/videos.html)", body)
            lang = "-zh" if "-zh" in preview else ""
            for name in names:
                self.assertIn(f"(docs/media/videos/{name}{lang}.webp)", body)
            self.assertIn(f"(docs/media/videos/{preview})", body)
            self.assertNotRegex(body, r"docs/media/grasp-.*\.gif")
            header = (CODE / "docs/media/videos" / preview).read_bytes()[:80]
            self.assertEqual(header[:4], b"RIFF")
            self.assertIn(b"ANIM", header)

    def test_launchers_and_native_modules(self):
        for path in ("lab", "studio", "libero_lab/setup_sim.sh", "inference/setup_models.sh",
                     "libero_lab/requirements-sim.txt", "libero_lab/test_runtime.py"):
            self.assertTrue((CODE / path).is_file(), path)
        from libero_lab import budget, report_text
        self.assertEqual(Path(budget.__file__).parent, CODE / "libero_lab")
        self.assertEqual(Path(report_text.__file__).parent, CODE / "libero_lab")
        for mod in ("worker", "capture", "report", "monitor", "control", "experiment", "sim"):
            self.assertTrue((CODE / "libero_lab" / (mod + ".py")).is_file())

    def test_standalone_sources_exist(self):
        from easyembodied.jepa_study.bundle import CODE as jepa
        from easyembodied.jepa_forecast.bundle import SOURCE as forecast
        from easyembodied.pi_study.bundle import SOURCE as pi
        from easyembodied.rua_study.bundle import SOURCE as rua
        from easyembodied.rua_calibration.bundle import FILES as calibration
        for source in (jepa, forecast, pi, rua, calibration):
            self.assertIn("paths/__init__.py", source)
            self.assertNotIn("paths.py", source)
            for relative in source:
                self.assertTrue((CODE / relative).is_file(), relative)
        for relative in ("paths/legacy.py", "paths/relocations.json", "libero_lab/__init__.py",
                         "libero_lab/worker.py", "libero_lab/audit.py", "libero_lab/requirements-sim.txt"):
            self.assertIn(relative, pi)


class ArchiveProvenance(unittest.TestCase):
    def test_historical_paths(self):
        self.assertEqual(legacy.source_path("worker.py"), CODE / "libero_lab/worker.py")
        self.assertEqual(legacy.source_path("paths.py"), CODE / "paths/__init__.py")
        self.assertEqual(legacy.source_path("inference/pi05.py"), CODE / "inference/pi05.py")
        for name in ("", "/worker.py", "../worker.py", "x/../../worker.py"):
            with self.assertRaises(ValueError):
                legacy.source_path(name)

    def test_only_the_exact_recorded_source_transition_is_allowed(self):
        old = sha256(b"before").hexdigest()
        new = sha256(b"after").hexdigest()
        name = "libero_lab/worker.py"
        entries = {name: {"before": old, "after": new}}
        with tempfile.TemporaryDirectory() as temp, patch.object(legacy, "CODE", Path(temp)), \
                patch.object(legacy, "_relocations", return_value=entries):
            target = Path(temp) / name
            target.parent.mkdir()
            target.write_bytes(b"after")
            sibling = target.with_name("other.py")
            sibling.write_bytes(b"after")
            self.assertTrue(legacy.matches_source(target, old))
            self.assertTrue(legacy.matches_source(target, new))
            self.assertFalse(legacy.matches_source(sibling, old))
            self.assertFalse(legacy.matches_source(target, "0"*64))
            self.assertTrue(legacy.matches_sources({"worker.py": old}, (name,)))
            self.assertTrue(legacy.matches_sources({name: new}, (name,)))
            self.assertFalse(legacy.matches_sources({name: old}, (name,)))
            self.assertFalse(legacy.matches_sources({"worker.py": new}, (name,)))
            self.assertFalse(legacy.matches_sources({}, (name,)))
            self.assertFalse(legacy.matches_sources({"worker.py": old, "extra": old}, (name,)))
            target.write_bytes(b"other")
            self.assertFalse(legacy.matches_source(target, old))
            self.assertFalse(legacy.matches_source(target, new))
            self.assertFalse(legacy.matches_sources({"worker.py": old}, (name,)))

    def test_historical_report_comparison_still_rejects_changed_measurements(self):
        from easyembodied.pi_study.report import check_report
        pairs = json.loads((CODE / "paths/relocations.json").read_bytes())["files"]
        stored = {"design": {"sources": {"worker.py": pairs["libero_lab/worker.py"]["before"]}},
                  "analysis_sha256": pairs["easyembodied/pi_study/report.py"]["before"],
                  "audit_sha256": {}, "successes": 4}
        from easyembodied.pi_study.report import AUDIT_FILES
        stored["audit_sha256"] = {
            Path(path).name: pairs[path]["before"] if path in pairs else sha256((CODE / path).read_bytes()).hexdigest()
            for path in AUDIT_FILES
        }
        current = dict(stored, analysis_sha256=pairs["easyembodied/pi_study/report.py"]["after"],
                       audit_sha256={p: sha256((CODE / p).read_bytes()).hexdigest() for p in AUDIT_FILES})
        check_report(stored, current)
        with self.assertRaises(ValueError):
            check_report(stored, dict(current, successes=5))
        with self.assertRaises(ValueError):
            check_report(dict(stored, analysis_sha256="0" * 64), current)
        with self.assertRaises(ValueError):
            check_report(dict(stored, audit_sha256={}), current)
