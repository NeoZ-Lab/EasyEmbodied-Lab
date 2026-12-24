"""A learner can inspect one study without simulator assets, the scheduler or a training stack."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile, ZipInfo

from easyembodied.workbench.evidence import independent
from easyembodied.workbench.lab import Lab
from easyembodied.workbench.lessons import LABS
from easyembodied.workbench.packages import Downloads, EXPERIMENTS
from easyembodied.workbench.study_packs import SOURCES, pack, read_archive


class OneStudy(TestCase):
    def setUp(self):
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        self.run = self.root / "rua-calibration"
        self.run.mkdir()
        self.out = self.root / "only"
        self.out.mkdir()
        with ZipFile(self.run / "rua-calibration-source.zip", "x") as src:
            src.writestr("app.py", 'raise RuntimeError("Do not execute studied code")\n')

    def test_registry_and_source_only(self):
        self.assertEqual(set(SOURCES), set(EXPERIMENTS))
        self.assertEqual({lab[0] for lab in LABS}, set(SOURCES))
        first = pack(self.root, "rua_cal", self.out, False)
        self.assertEqual(list(first), ["rua_cal-source.zip"])
        with ZipFile(self.out / "rua_cal-source.zip") as src:
            names = [Path(n).name for n in src.namelist()]
            self.assertIn("START.md", names)
            self.assertIn("app.py", names)
            self.assertNotIn("OPEN.html", names)
        with self.assertRaises(FileExistsError):
            pack(self.root, "rua_cal", self.out, False)

    def test_study_only_keeps_one_card_and_its_own_lesson(self):
        both = ["Two", "二"]
        card = dict(title=both, caption=both, note=both, columns=["count"], rows=[[2]])
        (self.run / "card.json").write_text(json.dumps(dict(title=both, cards=[card])))
        (self.run / "index.html").write_bytes(b"<title>Recorded only</title>")
        (self.root / "jepa").mkdir()
        (self.root / "jepa/card.json").write_bytes(b"invalid")
        study = independent(self.root, ["rua_cal"])
        self.assertEqual(list(study["groups"]), ["rua_cal"])
        with self.assertRaisesRegex(ValueError, "Missing"):
            independent(self.root, ["rua_lab"])
        with ZipFile(self.run / "rua-calibration-evidence.zip", "x") as src:
            src.writestr("run/measurements.json", "[]")
        files = pack(self.root, "rua_cal", self.out, True)
        (self.out / "packages.json").write_text(json.dumps(files))
        downloads = Downloads(self.out)
        self.assertEqual(files["rua_cal-evidence.zip"],
                         sha256(downloads.read("rua_cal-evidence.zip")).hexdigest())
        prefix = "EasyEmbodied-rua-calibration/"
        with ZipFile(self.out / "rua_cal-evidence.zip") as z:
            page = z.read(prefix + "OPEN.html").decode()
            body = json.loads(page.split('id="frozen"', 1)[1].split(">", 1)[1].split("</script>", 1)[0])
            self.assertEqual(body["catalog"]["lessons"], {"rua_cal": "rua-fit.html"})
            self.assertEqual(body["catalog"]["study"], study)
            self.assertEqual(body["runs"], {})
            self.assertFalse(body["catalog"]["methods"])
            self.assertEqual(z.read(prefix + "rua-fit.html"), (self.run / "index.html").read_bytes())

    def test_reject_links_unsafe_paths_and_duplicate_files(self):
        test = self.root / "unsafe.zip"
        for item in ("../x.py", "file.pt", "/x.py", "a\\b.json", "x.py", "symlink.py"):
            with self.subTest(item=item):
                with ZipFile(test, "w") as z:
                    name = ZipInfo(item)
                    if item == "symlink.py":
                        name.external_attr = 0o120777 << 16
                    z.writestr(name, "data")
                with self.assertRaises(ValueError):
                    read_archive(test, "", {"x.py"})

    def test_invalid_or_empty_catalog_cannot_start(self):
        with self.assertRaises(ValueError):
            Lab()
        report = self.out / "study.json"
        for group in ({}, {"missing": {}}):
            report.write_text(json.dumps(dict(sources={}, groups=group)))
            with self.assertRaises(ValueError):
                Lab(study=report)
