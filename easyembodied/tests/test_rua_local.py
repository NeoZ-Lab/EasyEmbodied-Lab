"""Exercise the public Fast-RUA wire boundary without a GPU, weights or recorded votes."""
from dataclasses import replace
import base64
from io import BytesIO, StringIO
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from easyembodied import rua_local
from easyembodied.panda import Cup
from playground.cup_policy import key


def example():
    view = base64.b64encode(bytes(47**2)).decode()
    return Cup("panda", (), (575.123, -12.0054, 70), 21, (51, 27), (view, view), 47, 10.2, 17.5225, 6.0)


class RuaProtocol(unittest.TestCase):
    def test_visible_fields_only(self):
        data = example()
        row = rua_local.request("clock-1", data)
        e = row["evidence"]
        self.assertEqual(set(e), {"views", "image_ages", "estimated_xyz_mm", "wrist_size", "peak"})
        self.assertEqual(e["image_ages"], [51, 27])
        self.assertEqual(e["estimated_xyz_mm"], [575.1, -12.0, 70.0])
        self.assertEqual(e["peak"], 17.5225)
        self.assertEqual(rua_local.digest(e), key(e))
        copy = dict(vars(data), displacement_mm=2000, prompt_peak=1.0, fault=True, outcomes={"inspect": True})
        self.assertEqual(rua_local.request("clock-2", copy)["evidence"], e)
        blind = rua_local.request("clock-1", replace(data, ratio=None))["evidence"]
        self.assertIsNone(blind["peak"])
        self.assertNotEqual(rua_local.digest(blind), rua_local.digest(e))

    def test_early_advice_uses_only_the_age_at_request(self):
        data = replace(example(), wrist_age=(39, 15), ratio=0.54)
        early = rua_local.request("tick-60", data, lead_ticks=12)["evidence"]
        self.assertEqual(early["lead_ticks"], 12)
        self.assertEqual(early["image_ages"], [39, 15])
        prompt = "The arm has just arrived over the old cup location. Gripper open, before descent."
        txt = rua_local._approach(prompt, 12)
        self.assertNotIn("arrived", txt)
        self.assertIn("in 12 control ticks", txt)
        with self.assertRaises(ValueError):
            rua_local._approach("unknown template", 12)
        for lead in (True, 12.0, -1, 73):
            with self.subTest(lead=lead), self.assertRaises(ValueError):
                rua_local.request("request-1", data, lead_ticks=lead)

    def test_observation_validation(self):
        for bad in (dict(size=True), dict(size=48), dict(robot="g1"),
                    dict(wrist_rgb332=("bad", "bad")), dict(wrist_rgb332=("AA==", "AA==")),
                    dict(wrist_age=(3, 7)), dict(wrist_age=(3, False)), dict(wrist_age=(3, -1)),
                    dict(estimated_mm=(0, 0, float("nan"))), dict(estimated_mm=(True, 0, 0)),
                    dict(ratio=float("inf")), dict(ratio=-0.1), dict(ratio=False)):
            with self.subTest(field=next(iter(bad))), self.assertRaises(ValueError):
                rua_local.request("request-1", replace(example(), **bad))
        for name in ("", "x" * 129, "abc\n", None, 2):
            with self.subTest(name=name), self.assertRaises(ValueError):
                rua_local.request(name, example())

    def test_reject_extra_fields_invalid_lines_and_resume(self):
        row = rua_local.request("valid", example())
        good = json.dumps(row).encode()
        bad = (b"?", b"\xff", b"[]", b'{"id":"a","id":"b"}', b"x" * 33000,
               json.dumps(dict(row, next_step="inspect")).encode(),
               json.dumps(dict(row, evidence=dict(row["evidence"], seed=77))).encode(),
               json.dumps(dict(row, evidence=dict(row["evidence"], lead_ticks=0))).encode(),
               json.dumps(dict(row, evidence=dict(row["evidence"], peak=float("nan")))).encode())
        received = []

        class Recorder:
            ready = dict(status="ready")

            @staticmethod
            def run(e):
                received.append(e)
                return dict(status="ok", digest=rua_local.digest(e))

        replies = StringIO()
        source = BytesIO(b"\n".join((*bad, good, b"")))
        self.assertEqual(rua_local._serve(Recorder(), source, replies), 0)
        results = [json.loads(x) for x in replies.getvalue().splitlines()]
        self.assertEqual([x["status"] for x in results], ["ready", *(["invalid"] * len(bad)), "ok"])
        self.assertEqual(results[-1]["id"], "valid")
        self.assertEqual(received, [row["evidence"]])

    def test_require_a_single_explicit_device_before_importing_torch(self):
        with patch.object(Path, "is_dir", return_value=True), patch.object(Path, "is_file", return_value=True):
            for visible in ("", "0,1"):
                with self.subTest(visible=visible), patch.dict("os.environ", CUDA_VISIBLE_DEVICES=visible):
                    with self.assertRaisesRegex(ValueError, "CUDA_VISIBLE_DEVICES"):
                        rua_local._Worker(Path(__file__), batch=False, warmup=1)

    def test_failed_worker_has_no_default_advice(self):
        class Broken:
            ready = dict(status="ready")

            @staticmethod
            def run(e):
                raise RuntimeError("private details")

        source = BytesIO(json.dumps(rua_local.request("test", example())).encode())
        out = StringIO()
        self.assertEqual(rua_local._serve(Broken(), source, out), 1)
        self.assertEqual(json.loads(out.getvalue().splitlines()[-1]),
                         dict(status="failed", id="test", cause="RuntimeError"))
        with self.assertRaises(FileNotFoundError):
            rua_local._Worker(Path(__file__), batch=False, warmup=1)
