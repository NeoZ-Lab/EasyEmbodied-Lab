"""Paired-view timing, evidence integrity and still-frame fidelity."""
from base64 import b64decode
from hashlib import sha256
from importlib.util import find_spec
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile
import zlib

from easyembodied.workbench.pi_view import _files, _pair, _png, render


def lane(n, change=None):
    actions = [[0.] * 7 for _ in range(n)]
    xyz = [[0., 0., 0.] for _ in range(n+1)]
    if change is not None:
        actions[change][0] = .4
        for t in range(change+1, n+1):
            xyz[t] = [3., 4., 0.]
    return dict(steps=n, commands=actions, xyz=xyz)


class Timing(unittest.TestCase):
    def test_first_command_precedes_measured_state(self):
        pair = _pair(lane(123), lane(220, 0), False)
        self.assertEqual(pair["first"], 0)
        self.assertEqual(len(pair["distance"]), 124)
        self.assertEqual(pair["distance"][:2], [0., 5.])

    def test_step_20_mask_only_changes_the_next_action(self):
        pair = _pair(lane(95), lane(94, 20), True)
        self.assertEqual(pair["first"], 20)
        self.assertEqual(pair["distance"][:21], [0.] * 21)
        self.assertEqual(pair["distance"][21], 5.)

    def test_rejects_an_earlier_change_or_no_difference(self):
        for other in (lane(100, 19), lane(100), lane(100, 21)):
            with self.assertRaises(ValueError):
                _pair(lane(100), other, True)
        changed = lane(100, 20)
        changed["xyz"][20][2] = 1.
        with self.assertRaisesRegex(ValueError, "physical states"):
            _pair(lane(100), changed, True)


class Export(unittest.TestCase):
    def test_rejects_changed_payload_and_non_numeric_media(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "evidence.zip"
            expected = sha256(b"{}").hexdigest()
            for name, payload in (("summary.json", b"{}"), ("test.json", b"changed"), ("video.mp4", b"{}")):
                with ZipFile(path, "w") as z:
                    z.writestr("manifest.json", json.dumps({"sha256": {name: expected}}))
                    z.writestr(name, payload)
                if name == "summary.json":
                    self.assertEqual(_files(path), {name: b"{}"})
                else:
                    with self.assertRaises(ValueError):
                        _files(path)

    def test_standalone_template_and_escaped_json(self):
        with patch("easyembodied.workbench.pi_view.panel", return_value=dict(data="</script><script>x")):
            html = render(None)
        self.assertIn("Author ZZH", html)
        self.assertIn("作者 ZZH", html)
        self.assertIn(r"\u003c/script>", html)
        self.assertNotIn("__DATA__", html)
        for marker in ("<video", "<audio", "fetch(", "setInterval(", "<script src=", "</script><script>x"):
            self.assertNotIn(marker, html)

    @unittest.skipUnless(find_spec("numpy"), "NumPy needed to decode camera arrays")
    def test_original_pixels_survive_png_export(self):
        import numpy as np

        rgb = np.arange(256*256*3, dtype=np.uint8).reshape(256, 256, 3)
        raw = b64decode(_png(rgb))
        self.assertEqual(raw[1:4], b"PNG")
        self.assertEqual(raw[37:41], b"IDAT")
        rows = zlib.decompress(raw[41:41+int.from_bytes(raw[33:37], "big")])
        self.assertEqual(rows, b"".join(b"\x00" + r.tobytes() for r in rgb))
        with self.assertRaises(ValueError):
            _png(rgb[:3])


if __name__ == "__main__":
    unittest.main()
