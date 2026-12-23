"""Run with python -m unittest -v panda_lab.test_lab. No test downloads assets."""
import copy
from hashlib import sha256
from importlib.util import find_spec
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from panda_lab import assets

SIM_PACKAGES = all(find_spec(name) is not None for name in ("numpy", "mujoco"))


def data(name):
    return json.loads((assets.DATA / name).read_text(encoding="utf-8"))


class Installation(unittest.TestCase):
    def test_listing(self):
        files = assets.manifest()
        self.assertEqual(sum(v["bytes"] for v in files.values()), 34317272)
        self.assertEqual(len([s for s in files if s.startswith("assets/")]), 67)
        for entry in files.values():
            self.assertRegex(entry["sha256"], "^[a-f0-9]{64}$")

    def test_local_import_and_preservation(self):
        payload = b"local fixture"
        listing = {"panda.xml": dict(bytes=len(payload), sha256=sha256(payload).hexdigest())}
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, EMBODIED_DATA=tmp), \
                patch.object(assets, "manifest", return_value=listing), patch.object(assets, "urlopen") as remote:
            source = Path(tmp) / "panda.xml"
            source.write_bytes(b"incorrect")
            with self.assertRaises(ValueError):
                assets.install(source.parent)
            self.assertFalse(assets.directory().exists())
            source.write_bytes(payload)
            target = assets.install(source.parent)
            self.assertEqual(target, assets.directory())
            self.assertEqual(assets.install(), target)
            (target / "panda.xml").write_bytes(b"modified")
            with self.assertRaises(ValueError):
                assets.install(source.parent)
            self.assertEqual((target / "panda.xml").read_bytes(), b"modified")
            remote.assert_not_called()

    def test_corrupt_download(self):
        expected = dict(bytes=3, sha256=sha256(b"abc").hexdigest())
        with patch.object(assets, "urlopen") as remote, patch.object(assets.time, "sleep"):
            response = remote.return_value.__enter__.return_value
            response.geturl.return_value = assets.BASE + "panda.xml"
            response.read.return_value = b"bad"
            with self.assertRaises(OSError):
                assets.download("panda.xml", expected)
            self.assertEqual(remote.call_count, 3)


class Records(unittest.TestCase):
    def test_reference_and_votes_are_separate(self):
        references = data("reference.json")
        self.assertEqual(set(references), {f"{group}-{seed}" for group in ("normal", "shift")
                                           for seed in [*range(8), *range(440, 456)]})
        votes = data("rua.json")["index"]
        self.assertEqual({v["evidence"] for v in references.values()}, set(votes))
        for row in votes.values():
            self.assertEqual(set(row), {"tool", "normal", "reverse", "scores"})
            self.assertEqual(set(row["scores"]), {"with", "without"})
            for pair in row["scores"].values():
                self.assertEqual(len(pair), 2)
                for table in pair:
                    self.assertEqual(set(table), {"reuse", "inspect"})
                    self.assertAlmostEqual(sum(table.values()), 1, places=4)
        self.assertEqual(set(data("thresholds.json")["scenes"]), {"home"})
        self.assertEqual(sha256((assets.DATA / "home.npz").read_bytes()).hexdigest(),
                         "e6ad46f5cfca84e444b35dde52a6d18084b90104a01d8f305054e4c2cbc02476")


@unittest.skipUnless(SIM_PACKAGES, "Install panda_lab/requirements.txt to run simulation tests")
class Experiment(unittest.TestCase):
    def test_vote_order_breaks_ties(self):
        from panda_lab.experiment import vote
        tied = dict(inspect=0.5, reuse=0.5)
        self.assertEqual(vote(tied), "reuse")
        self.assertEqual(vote(tied, reverse=True), "inspect")
        with self.assertRaises(ValueError):
            vote(dict(inspect=1.1, reuse=-0.1))

    @unittest.skipUnless((assets.directory() / "panda.xml").is_file(), "Run python -m panda_lab fetch first")
    def test_shift1_uses_one_live_prefix_and_two_live_branches(self):
        from playground.common import World
        from panda_lab.experiment import compare, run
        assets.verify(assets.directory())
        advance = World.advance
        calls = []

        def measured(world):
            calls.append(world.frame)
            return advance(world)

        with patch.object(World, "advance", measured), patch.object(assets, "urlopen") as remote:
            result = run(["shift-1"])
            remote.assert_not_called()
        self.assertEqual(calls, [*range(72), *range(72, 136), *range(72, 436)])
        row = result["cases"][0]
        self.assertTrue(result["passed"], row["errors"])
        for action, expected in (("reuse", (False, 136, 5.44)), ("inspect", (True, 436, 17.44))):
            path = row["paths"][action]
            self.assertEqual(path["start"], row["start"])
            self.assertEqual((path["ok"], path["end"], path["seconds"]), expected)
        self.assertNotEqual(row["paths"]["reuse"]["target_mm"], row["paths"]["inspect"]["target_mm"])
        if row["matched"]:
            self.assertEqual(row["votes"]["with"], ["reuse", "inspect"])
            self.assertEqual(row["votes"]["without"], ["reuse", "reuse"])
            self.assertEqual(row["reason"], "fallback")
        reference = data("reference.json")["shift-1"]
        changed = copy.deepcopy(row)
        changed["paths"]["reuse"]["seconds"] = 0.0
        self.assertFalse(compare(changed, reference, strict=False)["passed"])
        changed = copy.deepcopy(row)
        changed["paths"]["inspect"]["final"] = "wrong"
        self.assertTrue(compare(changed, reference, strict=False)["passed"])
        self.assertFalse(compare(changed, reference, strict=True)["passed"])


if __name__ == "__main__":
    unittest.main()
