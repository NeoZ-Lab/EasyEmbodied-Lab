"""Offline tests for the local CPU teaching session. Author ZZH."""
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from easyembodied.vla_live import Session
from easyembodied.vla_live.data import MASKS, PANEL, metrics, observations, validate
from easyembodied.vla_live.session import environment
from easyembodied.vla_live.worker import _offline


def images():
    return [dict(frame=i, case=f"demo-{i // 3}", tick=i % 3 * 30, reset=4, seed=42 + i,
                 suite="libero_spatial", state=[0.] * 8, instruction="Turn </script> away",
                 image_sha256=["a" * 64, "b" * 64], pngs=[b"image", b"other"]) for i in range(24)]


class TeachingSession(unittest.TestCase):
    def test_constructor(self):
        with patch("subprocess.Popen") as spawn, patch.dict(os.environ, {"EASYEMBODIED_VLA_PYTHON": "/cpu/bin/python"}):
            self.assertEqual(Session("unused").python, "/cpu/bin/python")
            s = Session("unused", python=sys.executable)
            self.assertEqual(s.python, sys.executable)
            s.close()
            spawn.assert_not_called()

    def test_page_without_weights(self):
        with patch("easyembodied.vla_live.session.observations", side_effect=lambda _: images()) as fetch:
            session = Session("unused")
            page = session.page()
            self.assertIsInstance(page, bytes)
            self.assertIs(session.page(), page)
            self.assertIsNone(session._worker)
            fetch.assert_called_once()
        html = page.decode()
        self.assertNotIn("Turn </script>", html)
        self.assertIn("connect-src 'self'", html)
        self.assertIn('fetch("/api/vla"', html)
        self.assertNotIn("http://", html)
        self.assertNotIn("https://", html)
        self.assertIn("作者 ZZH", html)
        payload = json.loads(html.split('id="records" type="application/json">')[1].split("</script>")[0])
        self.assertEqual(len(payload["frames"]), 24)
        self.assertEqual(payload["panel"], PANEL)
        self.assertNotIn("actions", html.split('id="records" type="application/json">')[1].split("</script>")[0])

    def test_fields_are_strict(self):
        forbidden = [None, [], {}, {"frame": -1}, {"frame": 24}, {"frame": True},
                     {"frame": "1"}, {"frame": 1.1}, {"frame": 0, "mask": []}, {"frame": 0, "mask": "any"},
                     *({"frame": 0, key: "other"} for key in ("python", "url", "file", "path", "seed", "device")),
                     *({"frame": 0, "instruction": x} for x in (
                         "a" * 161, None, 12, [], {}, "a\nb", "line\t2", "a\0b", "a\u202eb", "a\ud800",
                         "../some-file", "<script>", "https://example.org", "a\\b", "／etc／", "a; b", "a | b"))]
        session = Session("unused")
        with patch("subprocess.Popen") as spawn:
            for params in forbidden:
                with self.subTest(params=params), self.assertRaises(ValueError):
                    session.run(params)
            spawn.assert_not_called()

    def test_no_instruction_and_empty_text_differ(self):
        self.assertEqual(validate({"frame": 0}), {"frame": 0, "mask": "none"})
        self.assertEqual(validate({"frame": 0, "instruction": ""})["instruction"], "")
        for frame in range(24):
            for mask in MASKS:
                request = {"frame": frame, "mask": mask, "instruction": "Pick up the bowl."}
                self.assertEqual(request, validate(request))
        self.assertEqual(validate({"frame": 23, "instruction": "  请把黑碗放在盘中。 "})["instruction"], "请把黑碗放在盘中。")

    def test_disabled_network_and_no_host_secrets(self):
        with TemporaryDirectory() as d, patch.dict(os.environ, {"HF_TOKEN": "fixture", "CUDA_VISIBLE_DEVICES": "9"}):
            env = environment(Path(d))
            self.assertEqual(env["CUDA_VISIBLE_DEVICES"], "")
            self.assertNotIn("HF_TOKEN", env)
            self.assertEqual(env["OMP_NUM_THREADS"], "2")
            self.assertEqual(env["HF_HUB_OFFLINE"], "1")
            for event in ("socket.connect", "socket.bind", "socket.getaddrinfo", "socket.sendto"):
                with self.assertRaises(PermissionError):
                    _offline(event, ())

    def test_busy(self):
        session = Session("unused")
        with session._lock, self.assertRaisesRegex(RuntimeError, "busy"):
            session.run({"frame": 1})

    def test_reject_unverified_panel(self):
        with TemporaryDirectory() as temporary:
            folder = Path(temporary) / "panel"
            folder.mkdir()
            (folder / "complete.json").write_text('{"episodes":{"other.json":"123"}}')
            with self.assertRaisesRegex(RuntimeError, "verified"):
                observations(folder.parent)

    def test_command_windows(self):
        a = [[0.] * 7 for _ in range(50)]
        b = deepcopy(a)
        b[9][6] = 2.
        b[10][0] = 4.
        x = metrics(a, b)
        self.assertEqual(x["first"]["mae"], 0)
        self.assertEqual(x["tenth"]["flip"], 1.)
        self.assertEqual(x["prefix10"]["flip"], .1)
        self.assertEqual(x["prefix10"]["arm_mae"], 0)
        self.assertAlmostEqual(x["prefix10"]["mae"], 2 / 70)
        self.assertAlmostEqual(x["full50"]["mae"], 6 / 350)
        b[40][0] = float("nan")
        with self.assertRaises(RuntimeError):
            metrics(a, b)
        with self.assertRaises(RuntimeError):
            metrics(a, a[:4])


if __name__ == "__main__":
    unittest.main()
