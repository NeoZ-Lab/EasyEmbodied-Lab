"""Offline checks of the policy exercise, paired losses and the bilingual gallery."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from easyembodied.config import EXAMPLES, read_config, resolve
from easyembodied.records import execute, paired_digest, save
from tools.compare_runs import compare_runs
from tools.gallery import CLASSROOM, build


def lesson(policy=EXAMPLES / "recheck.py"):
    cfg = dict(read_config("lesson"), methods=["base", "jepa", "mixed"])
    return execute(resolve(cfg, policy=policy))


class SavedExperiments(unittest.TestCase):
    def test_change_only_the_cutoff(self):
        original = lesson()
        with TemporaryDirectory() as d:
            file = Path(d) / "my_policy.py"
            src = (EXAMPLES / "recheck.py").read_text(encoding="utf-8")
            file.write_text(src.replace("ratio > 1.0", "ratio > 6.0"), encoding="utf-8")
            candidate = lesson(file)
        result = compare_runs(original, candidate)
        self.assertEqual(result["cases"], 108)
        self.assertEqual(len(set(result["policy_sha256"])), 2)
        shifted = result["metrics"]["shift"]["B"]
        self.assertEqual(len(shifted["changed"]), 24)
        self.assertEqual(shifted["losses"], ["shift-1", "shift-5", "shift-7", "shift-442",
                                               "shift-446", "shift-447", "shift-455"])
        self.assertEqual(shifted["wins"], [])
        self.assertEqual(result["metrics"]["g1"]["B"]["changed"], [])

    def test_mismatched_evidence_is_rejected(self):
        base = lesson()
        with self.assertRaisesRegex(ValueError, "saved method"):
            compare_runs(base, base, "absent")
        for field, value in (("tick", 99), ("group", "changed"), ("observation", {}),
                             ("outcomes", {}), ("id", "x")):
            bad = deepcopy(base)
            bad["trials"][0][field] = value
            bad["manifest"]["paired_sha256"] = paired_digest(bad["trials"])
            with self.subTest(field=field), self.assertRaises(ValueError):
                compare_runs(base, bad)
        bad = deepcopy(base)
        bad["manifest"]["config"]["seed"] = 1
        with self.assertRaisesRegex(ValueError, "settings"):
            compare_runs(base, bad)

    def test_gallery_has_a_blind_entry_and_preserves_existing_files(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            with self.assertRaisesRegex(ValueError, "No completed"):
                build(root)
            run = lesson()
            file = save(run, root / "A & B")
            (root / "partial").mkdir()
            entry = build(root)
            text = entry.read_text(encoding="utf-8")
            raw = text.split('id="catalog" type="application/json">')[1].split("</script>")[0]
            card, = json.loads(raw)
            self.assertEqual((card["case"], card["n"]), ("shift-447", 108))
            self.assertIn("view=practice", card["href"])
            self.assertIn("A%20%26%20B", card["href"])
            self.assertNotIn("shift-", card["href"])
            self.assertIn("data-try=", file.read_text(encoding="utf-8"))
            with self.assertRaises(FileExistsError):
                build(root)
            self.assertEqual(entry.read_text(encoding="utf-8"), text)

    def test_optional_classroom_reuses_existing_pages_and_omits_ids_from_quiz_links(self):
        from urllib.parse import parse_qs, urlsplit

        with TemporaryDirectory() as d:
            root = Path(d)
            run = lesson()
            save(run, root / "quiz")
            text = build(root, classroom=True).read_text(encoding="utf-8")
            for k, src in CLASSROOM.items():
                self.assertEqual((root / "classroom" / k).read_bytes(), (EXAMPLES.parent / src).read_bytes())
            raw = text.split('id="catalog" type="application/json">')[1].split("</script>")[0]
            href = json.loads(raw)[0]["href"]
            self.assertNotIn("shift-", href)
            query = parse_qs(urlsplit(href).fragment)
            positions = query["motion"][0].split(",")
            self.assertEqual(len(positions), 8)
            self.assertIn(query["item"][0], positions)
            self.assertIn('<section id="classroom">', text)
            with self.assertRaises(FileExistsError):
                build(root, classroom=True)

    def test_paired_hash_checked_before_indexing(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            run = lesson()
            run["trials"][0]["tick"] = 999
            save(run, root / "tampered")
            with self.assertRaisesRegex(ValueError, "inconsistent"):
                build(root)
            self.assertFalse((root / "index.html").exists())


if __name__ == "__main__":
    unittest.main()
