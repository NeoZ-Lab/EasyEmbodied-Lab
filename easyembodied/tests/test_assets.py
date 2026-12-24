"""Offline tests for the G1 asset installer. No meshes or network needed."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import piano_assets as assets


class PianoAssets(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "installed"
        self.source = self.root.parent / "source"
        self.data = {"LICENSE": b"notice", "scene/body.xml": b"body", "mesh/part.stl": b"part"}
        manifest = {name: (len(b), sha256(b).hexdigest()) for name, b in self.data.items()}
        change = patch.object(assets, "FILES", manifest)
        change.start()
        self.addCleanup(change.stop)
        for name, b in self.data.items():
            dest = self.source / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(b)

    def test_verified_subset_and_existing_files_are_preserved(self):
        (self.source / "other").write_bytes(b"unused")
        with patch.object(assets, "urlopen", side_effect=AssertionError):
            assets.install(self.root, self.source)
            self.assertFalse((self.root / "other").exists())
            assets.install(self.root)
            existing = self.root / "mesh/part.stl"
            existing.write_bytes(b"edit")
            with self.assertRaises(ValueError):
                assets.install(self.root, self.source)
            self.assertEqual(existing.read_bytes(), b"edit")

    def test_partial_or_untrusted_source_never_becomes_an_install(self):
        (self.source / "mesh/part.stl").write_bytes(b"p")
        with self.assertRaises(OSError):
            assets.install(self.root, self.source)
        self.assertFalse(self.root.exists())
        with patch.object(assets, "urlopen") as opened:
            stream = BytesIO(self.data["LICENSE"])
            stream.geturl = lambda: "http://example.invalid/"
            opened.return_value = stream
            with self.assertRaisesRegex(ValueError, "Insecure"):
                assets._download("LICENSE")

    def test_retries_truncated_download_and_rejects_wrong_hash(self):
        def response(content):
            stream = BytesIO(content)
            stream.geturl = lambda: assets.BASE + "LICENSE"
            return stream

        with patch.object(assets.time, "sleep"), patch.object(
            assets, "urlopen", side_effect=[response(b"n"), response(b"notice"), response(b"broken")]
        ):
            self.assertEqual(assets._download("LICENSE"), b"notice")
            with self.assertRaises(ValueError):
                assets._download("LICENSE")
