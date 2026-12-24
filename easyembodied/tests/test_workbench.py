"""The workbench reuses task clocks, reset fingerprints and trusted local checkpoints."""
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from easyembodied.config import EXAMPLES, read_config, resolve
from easyembodied.records import execute
from easyembodied.workbench import keys
from easyembodied.workbench.__main__ import export, page
from easyembodied.workbench.cup import Arm
from easyembodied.workbench.lab import DEMOS, Lab
from tools import check_parity
from tools.compare_runs import compare_runs


class Manifest(unittest.TestCase):
    def test_policy_and_model_are_separate(self):
        with TemporaryDirectory() as tmp:
            module = Path(tmp) / "trained.py"
            src = (EXAMPLES / "recheck.py").read_text()
            module.write_text(src + "\nMODEL_SHA256='not a digest'\n")
            with self.assertRaisesRegex(ValueError, "MODEL_SHA256"):
                resolve(read_config("lesson"), policy=module)
            sha = "01" * 32
            module.write_text(src + f"\nMODEL_SHA256='{sha}'\n")
            cfg = resolve(read_config("lesson"), policy=module)
            learned, old = execute(cfg), execute(replace(cfg, model_sha=None))
            self.assertNotIn("model_sha256", old["manifest"])
            self.assertNotEqual(cfg.policy_sha, sha)
            self.assertEqual(learned["manifest"]["model_sha256"], sha)
            self.assertEqual(compare_runs(learned, old)["model_sha256"], [sha, None])


class Workbench(unittest.TestCase):
    def test_request_does_not_select_server_paths(self):
        lab = object.__new__(Lab)
        lab.methods = {"piano": ["auto", "score"]}
        lab.students = {}
        req = dict(task="piano", methods=["auto", "score"], case=DEMOS["piano"], seed=17, mute=False)
        for change in (dict(seed=True), dict(mute=1), dict(methods=["auto", "no"]), dict(seed=18),
                       dict(path="custom"), dict(task="rua"), dict(methods=["auto"]),
                       dict(case=dict(req["case"], slot=16)), dict(case=dict(req["case"], step=9)),
                       dict(case=dict(req["case"], block=-1)), dict(mute=True)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                lab.run(dict(req, **change))

    def test_no_query_in_non_predictive_arm(self):
        arm = object.__new__(Arm)
        arm.methods = ["visual", "reuse", "inspect"]
        cue = SimpleNamespace(observed=SimpleNamespace(ratio=None, displacement_mm=8.))
        for k, action in (("visual", "reuse"), ("inspect", "inspect"), ("reuse", "reuse")):
            result = arm.decide(cue, k)
            self.assertFalse(result["queried"])
            self.assertIsNone(result["ratio"])
            self.assertEqual(result["action"], action)

    def test_embed_recorded_lesson_without_geometry_or_live_assets(self):
        self.assertNotIn("</script><b>", page({"text": "</script><b>"}))
        data = dict(initial={"piano": {}}, packs={"piano": "optional"})
        stub = SimpleNamespace(catalog=lambda: data,
                               run=lambda _: dict(sides=[dict(frames=[dict(pose=[0.], f=0)])]))
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "demo.html"
            export(stub, path)
            text = path.read_text()
            self.assertIn("Author ZZH", text)
            self.assertNotIn("__RUNS__", text)
            self.assertIn('"packs":{}', text)
            self.assertNotIn('"pose":[0.0]', text)
            with self.assertRaises(FileExistsError):
                export(stub, path)

    def test_matched_piano_tick_and_physical_key_events(self):
        if reason := check_parity.unavailable("piano"):
            self.skipTest(reason)
        from easyembodied.piano import _world, _perform, Options
        row = keys.play(DEMOS["piano"], [("retry", None, False), ("auto", None, False)])
        self.assertEqual(row["focus"], 56)
        side = row["sides"][0]
        raw = SimpleNamespace(seed=0, parameters=Options())
        expected, stream = _perform(_world(raw, "retry", 8, "delay6"))
        self.assertEqual(side["result"], expected)
        for f, src in zip(side["frames"][1:], stream[:-1], strict=True):
            self.assertEqual(f["input"], src["observation"])
            self.assertEqual(f["input"]["tick"]+1, f["f"])
            self.assertTrue(all(f[k] == src[k] for k in ("intent", "applied", "onsets")))
        self.assertNotEqual(side["result"]["action_sha256"], row["sides"][1]["result"]["action_sha256"])

    def test_baseline_does_not_load_a_world_model(self):
        if reason := check_parity.unavailable("panda"):
            self.skipTest(reason)
        from panda_lab import experiment
        previous = experiment.configure()
        self.addCleanup(experiment.configure, previous)
        arm = object.__new__(Arm)
        arm.methods = ["reuse", "inspect"]
        arm.models = {}
        with patch("playground.predict.model", side_effect=AssertionError), \
                patch("playground.predict.limits", side_effect=AssertionError):
            row = arm.play(DEMOS["panda"], arm.methods)
        a, b = row["sides"]
        self.assertEqual(a["result"]["start"], b["result"]["start"])
        self.assertEqual([len(x["frames"]) for x in (a, b)], [x["result"]["end"]+1 for x in (a, b)])
        self.assertEqual(a["frames"][:73], b["frames"][:73])
        self.assertNotEqual(a["frames"][73]["checks"], b["frames"][73]["checks"])
        self.assertEqual(json.loads(json.dumps(row))["observation"]["ratio"], None)


    def test_lost_request_matches_evaluation(self):
        if reason := check_parity.unavailable("piano"):
            self.skipTest(reason)
        from easyembodied.pianobc.evaluate import play
        from easyembodied.piano import Options

        case = dict(DEMOS["piano"], slot=4, drop=2, block=0)
        cfg = SimpleNamespace(seed=0, parameters=Options(melody=case["melody"], steps=[8]))
        expected, stream = play(cfg, "score_rule", None, 8, 0, 4, 2)
        result = keys.play(case, [("score", None, False), ("auto", None, False)])
        a = result["sides"][0]
        self.assertEqual(result["focus"], 66)
        for key in ("start", "end", "action_sha256", "final", "f1"):
            self.assertEqual(a["result"][key], expected[key])
        self.assertEqual([f["f"] for f in a["frames"][1:] if f["intent"] != f["applied"]], [66])
        for f, original in zip(a["frames"][1:], stream[:-1], strict=True):
            self.assertEqual(f["input"], original["observation"])
            self.assertEqual(f["applied"], original["applied"])
        for change in (dict(drop=4), dict(drop=True), dict(block=1)):
            with self.assertRaises(ValueError):
                keys.play(dict(case, **change), [])


class LocalEvidence(unittest.TestCase):
    def test_packages_must_be_explicit_and_unchanged(self):
        from hashlib import sha256
        from zipfile import ZipFile
        from easyembodied.workbench.packages import Downloads

        self.assertEqual(Downloads().index, {})
        with TemporaryDirectory() as tmp:
            d = Path(tmp)
            path = d / "jepa-source.zip"
            with ZipFile(path, "x") as z:
                z.writestr("README.md", "sample")
            original = path.read_bytes()
            checksum = sha256(original).hexdigest()
            index = d / "packages.json"
            index.write_text(json.dumps({"../jepa-source.zip": checksum}))
            with self.assertRaises(ValueError):
                Downloads(d)
            index.write_text(json.dumps({path.name: checksum}))
            files = Downloads(d)
            self.assertEqual(files.read(path.name), original)
            self.assertEqual(files.index[path.name]["bytes"], len(original))
            for name in ("packages.json", "jepa-evidence.zip", "../" + path.name):
                with self.assertRaises(ValueError):
                    files.read(name)
            path.write_bytes(original + b"x")
            with self.assertRaisesRegex(ValueError, "checksum"):
                files.read(path.name)
            other = d / "unlisted"
            other.write_bytes(original)
            path.unlink()
            path.symlink_to(other)
            with self.assertRaises(ValueError):
                files.read(path.name)
            with self.assertRaises(ValueError):
                Downloads(d)

    def test_no_live_model_or_packages_by_default(self):
        from email.message import Message
        from unittest.mock import Mock
        from easyembodied.workbench.__main__ import handler

        lab = SimpleNamespace(catalog=lambda: {}, pages={}, geometry={})
        server = handler(lab)
        stub = object.__new__(server)
        stub.headers = Message()
        stub.headers["Host"] = "localhost:7877"
        stub.headers["Content-Type"] = "application/json"
        stub._reply = Mock()
        stub.send_error = Mock()
        stub.path = "/api/catalog"
        stub.do_GET()
        self.assertEqual(json.loads(stub._reply.call_args.args[0]), {"live_vla": False, "packages": {}})
        for path in ("/packages/vla-source.zip", "/live-vla.html"):
            stub.path = path
            stub.do_GET()
            stub.send_error.assert_called_with(404)
        stub.path = "/api/vla"
        stub.do_POST()
        stub.send_error.assert_called_with(404)
        stub.headers["Origin"] = "https://example.org"
        stub.do_POST()
        stub.send_error.assert_called_with(403)

    def test_linked_lessons_are_pinned_to_the_selected_study(self):
        from hashlib import sha256
        from easyembodied.workbench.lessons import pages, links

        content = b"<html></html>"
        study = {"groups": {"forecast": {}}, "sources": {"jepa-forecast/index.html": sha256(content).hexdigest()}}
        with TemporaryDirectory() as tmp:
            d = Path(tmp)
            report = d / "study.json"
            self.assertEqual(pages(study, report), {})
            html = d / "forecast.html"
            html.write_bytes(content)
            self.assertEqual(links(pages(study, report)), {"forecast": html.name})
            html.write_bytes(b"different")
            with self.assertRaisesRegex(ValueError, "Changed lesson"):
                pages(study, report)

    def test_forecast_preserves_pixels_and_acquisition_order(self):
        from base64 import b64decode
        from importlib.util import find_spec
        from hashlib import sha256
        import zlib
        if find_spec("numpy") is None:
            self.skipTest("Requires NumPy")
        import numpy as np
        from easyembodied.workbench.forecast import EARLY, SIZE, film
        rgb = np.random.default_rng(2).integers(0, 256, size=(len(EARLY), SIZE, SIZE, 3), dtype=np.uint8)
        body = b64decode(film(rgb))
        pixels = zlib.decompress(body[41:-16])
        n = SIZE * 3
        stride = n * len(EARLY) + 1
        saved = b"".join(pixels[i*stride+1+j*n:i*stride+1+(j+1)*n] for j in range(len(EARLY)) for i in range(SIZE))
        self.assertEqual(sha256(saved).digest(), sha256(rgb.tobytes()).digest())
        with self.assertRaises(ValueError):
            film(rgb[1:])
