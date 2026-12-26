"""Offline contracts for the optional tray example and the film tools. Author ZZH."""

import tempfile
import unittest
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

from examples.tray_shift import assets
from tools.films.takes import scene_name, tray_camera


class TrayAssets(unittest.TestCase):
    def test_upstream_listing(self):
        records = assets.manifest()
        self.assertIn(assets.REVISION, assets.BASE)
        self.assertEqual(sum(name.endswith(".stl") for name in records), 41)
        for entry in records.values():
            self.assertGreater(entry["bytes"], 0)
            self.assertRegex(entry["sha256"], "^[0-9a-f]{64}$")

    def test_bad_offline_copy_leaves_cache_and_source_alone(self):
        entry = {"bytes": 5, "sha256": sha256(b"right").hexdigest()}
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "cache" / "arm"
            src = Path(tmp) / "upstream"
            file = src / assets.XML
            file.parent.mkdir(parents=True)
            file.write_bytes(b"wrong")
            with (
                patch.object(assets, "manifest", return_value={assets.XML: entry}),
                patch.object(assets, "directory", return_value=dest),
                patch.object(assets, "download", side_effect=AssertionError("Unexpected network")),
            ):
                with self.assertRaisesRegex(ValueError, "B601-DM"):
                    assets.install(src)
                self.assertFalse(dest.exists())
                self.assertEqual(file.read_bytes(), b"wrong")
                file.write_bytes(b"right")
                self.assertEqual(assets.install(src), dest)
                self.assertEqual((dest / assets.XML).read_bytes(), b"right")
                (dest / assets.XML).write_bytes(b"other")
                with self.assertRaisesRegex(ValueError, "B601-DM"):
                    assets.install(src)
                self.assertEqual((dest / assets.XML).read_bytes(), b"other")


class TrayCameras(unittest.TestCase):
    def test_views_match_through_the_grasp(self):
        for arm in ("panda", "rebot"):
            for tick in range(119):
                self.assertEqual(tray_camera(arm + "-reuse", tick), tray_camera(arm + "-rescan", tick))
        self.assertEqual(scene_name("fingers"), "kitchen")
        with self.assertRaises(ValueError):
            scene_name("../another-recording")
        with self.assertRaises(ValueError):
            tray_camera("relay", 195)
