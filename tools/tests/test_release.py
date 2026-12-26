"""Regression tests for the files a reader gets from a source download."""
from copy import deepcopy
from pathlib import Path
import csv
import json
import re
import tempfile
import unittest
from unittest.mock import patch

from panda_lab import report
from libero_lab.report_text import render
from tools import build_learning, build_demo, build_monitor

ROOT = Path(__file__).resolve().parents[2]


class PandaEnvironment(unittest.TestCase):
    def test_simulators_use_distinct_pins(self):
        from panda_lab import runtime
        self.assertFalse(runtime.difference(dict(python="3.12.3", **runtime.pins())))
        wrong = runtime.difference(dict(python="3.10.22", mujoco="3.2.3", numpy="1.26.4"))
        for msg in ("3.2.3", "3.3.7", "LIBERO"):
            self.assertIn(msg, wrong)


class StudyGuide(unittest.TestCase):
    def test_renamed_duplicate_repository(self):
        guide = build_learning.read()
        with tempfile.TemporaryDirectory() as temp, patch.object(build_learning, "LEARN", Path(temp)):
            files = Path(temp)
            (files / "stages.json").write_text(json.dumps(guide))
            for field in ("id", "repo", "n"):
                items = deepcopy(guide["entries"])
                items[4][field] = items[3][field]
                (files / "repositories.json").write_text(json.dumps(items))
                with self.subTest(field=field), self.assertRaises(ValueError):
                    build_learning.read()

    def test_same_route_and_links_in_both_languages(self):
        data = build_learning.read()
        route = " → ".join(f"{i:03d}" for i in data["route"])
        for lang in ("en", "zh"):
            text = build_learning.markdown(data, lang)
            self.assertIn(route, text)
            self.assertNotIn("<details open", text)
            self.assertEqual(text.count("<details>"), 1 + len(data["stages"]))
            self.assertEqual(text.count("https://github.com/"), 100)

    def test_readmes_show_experiments_and_collapse_lessons(self):
        for name in ("README.md", "README.zh-CN.md"):
            text = (ROOT / name).read_text(encoding="utf-8")
            visible, _, rest = text.partition("<details>")
            with self.subTest(name=name):
                self.assertTrue(rest)
                self.assertNotRegex(text, r"(?i)<details\b[^>]*\bopen\b")
                for link in ("demo/index.html", "studies/index.html", "docs/vla-study",
                             "docs/rua-calibration", "docs/jepa-forecast", "docs/piano-rl"):
                    self.assertIn(link, visible)
                self.assertIn("docs/media/videos/", visible)
                for marker in ("first_lab/my_policy.py", "$easyembodied-lab",
                               "python -m panda_lab fetch", "001 → 003"):
                    before, found, _ = text.partition(marker)
                    self.assertTrue(found, marker)
                    self.assertGreater(before.count("<details>"), before.count("</details>"), marker)
                self.assertEqual(text.count("<details>"), text.count("</details>"))

    def test_pages_require_no_external_scripts(self):
        for name in ("demo/index.html", "learning/index.html", "panda_lab/example.html", "vla_lab/analysis.html",
                     "vla_lab/monitor.html", "studies/index.html"):
            page = (ROOT / name).read_text(encoding="utf-8")
            self.assertNotRegex(page, r"(?i)<script\b[^>]*\bsrc\s*=")
            self.assertNotRegex(page, r"""(?i)<(?:link|img)\b[^>]+(?:href|src)=["']https?:""")


class PublicResults(unittest.TestCase):
    def test_aggregate_view_rebuilds_without_models(self):
        from easyembodied.workbench.__main__ import Lab, export

        lab = Lab(study=ROOT / "studies/summary.json")
        self.assertEqual(lab.methods, {})
        self.assertEqual(lab.pages, {})
        self.assertEqual(set(lab.study), {"author", "charts", "groups", "sources"})
        self.assertEqual(lab.study["author"], "ZZH")
        self.assertFalse(lab.study["sources"])
        self.assertEqual(len(lab.study["groups"]), 13)
        self.assertEqual(sum(len(g["cards"]) for g in lab.study["groups"].values()), 38)
        for group in lab.study["groups"].values():
            self.assertEqual(set(group), {"title", "cards"})
            for card in group["cards"]:
                self.assertEqual(set(card), {"title", "columns", "rows", "note", "caption"})
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "study.html"
            export(lab, path)
            self.assertEqual(path.read_text(encoding="utf-8"), (ROOT / "studies/index.html").read_text(encoding="utf-8"),
                             "Re-export the public charts from studies/summary.json")

    def test_chart_rejects_mixed_units_and_ambiguous_counts(self):
        from easyembodied.workbench.lessons import check_charts

        spec = {"study": dict(table=0, columns=[1], reference=0)}
        for x, y in (("120 / 58", "1/10"), ("1/0", "2/3"), ("10/4", "1/2"), ("8/12", 7), ("—", 8),
                     ("101%", "1%"), ("1.0", "10%")):
            card = dict(columns=["Method", "Measure"], rows=[["A", x], ["B", y]])
            with self.subTest(x=x, y=y), self.assertRaises(ValueError):
                check_charts({"study": dict(cards=[card])}, spec)

    def test_project_links_use_the_canonical_repository(self):
        owner = "NeoZ-Lab/EasyEmbodied-Lab"
        self.assertIn("https://github.com/" + owner, (ROOT / "CITATION.cff").read_text(encoding="utf-8"))
        for name in ("README.md", "README.zh-CN.md"):
            body = (ROOT / name).read_text(encoding="utf-8")
            self.assertIn("https://github.com/" + owner + "/archive/refs/heads/main.zip", body)
            links = set(re.findall(r"https://raw\.githubusercontent\.com/([^\s)]+\.mp4)", body))
            self.assertEqual(len(links), 7)
            self.assertIn(f"{owner}/main/docs/media/videos/panda-rebot.mp4", links)
            for link in links:
                prefix = owner + "/main/"
                self.assertTrue(link.startswith(prefix))
                self.assertTrue((ROOT / link[len(prefix):]).is_file())


class ReportIntegrity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        text = (ROOT / "panda_lab/example.html").read_text(encoding="utf-8")
        cls.sample = json.loads(text.split('id="measurement" type="application/json">')[1].split("</script>")[0])

    def test_unmatched_votes_are_rejected(self):
        trial = deepcopy(self.sample)
        trial["cases"][0]["votes"] = {"with": ["inspect", "reuse"]}
        with self.assertRaisesRegex(ValueError, "cached votes"):
            report.render(trial)

    def test_mismatched_start_and_missing_frame(self):
        for field in ("start", "pose", "gap"):
            trial = deepcopy(self.sample)
            path = trial["cases"][0]["paths"]["inspect"]
            if field == "start":
                path["start"] = ""
            elif field == "pose":
                path["frames"][0]["pose"][0] += .01
            else:
                del path["frames"][5]
            with self.subTest(field=field), self.assertRaises(ValueError):
                report.render(trial)

    def test_html_text_cannot_close_data_block(self):
        trial = deepcopy(self.sample)
        trial["note"] = "</script><script>test()</script>"
        self.assertNotIn(trial["note"], report.render(trial))

    def test_bilingual_tables_have_matching_statistics(self):
        sample = dict(tag="sample", reference=None, trials=1, recordings=2,
                      totals={"C": {"calibration_overlap": 1}}, paired=[], detection=[],
                      observed_latency_ms={"rua": dict(n=3, median=10., p95=15., max=16.)},
                      groups=[dict(fault="shift", branch="C", successes=1, n=1, alarms=0,
                                   interventions=0, rua_calls=0, rua_steps=0, errors=0)])
        en, zh = render(sample), render(sample, zh=True)
        self.assertIn("diagnosis only", en)
        self.assertIn("开发诊断", zh)
        rows = lambda text: re.findall(r"^\| (?:shift|rua) .*$", text, re.M)
        self.assertEqual(len(rows(en)), 2)
        self.assertEqual(rows(en), rows(zh))

    def test_task5_decisions_and_outcomes(self):
        with (ROOT / "docs/libero-task5.csv").open(newline="", encoding="utf-8") as source:
            rows = list(csv.DictReader(source))
        keys = [(int(r["seed"]), r["condition"]) for r in rows]
        self.assertEqual(keys, [(s, c) for s in (20, 21, 22) for c in ("none", "shift", "slip")])
        self.assertEqual(sum(int(r["baseline_success"]) for r in rows), 8)
        self.assertEqual(sum(int(r["adaptive_steps"]) - int(r["baseline_steps"]) for r in rows), 13)
        self.assertEqual(sum(int(r["rua_calls"]) for r in rows), 6)
        self.assertEqual(sum(bool(r["executed_tool"]) for r in rows), 2)
        for r in rows:
            self.assertEqual(r["baseline_success"], r["adaptive_success"])
            self.assertEqual(r["same_through"], r["decision_step"] or r["baseline_steps"])
            if not r["decision_step"]:
                self.assertEqual(r["rua_calls"], "0")
                self.assertFalse(r["forward_tool"] or r["reverse_tool"] or r["executed_tool"])
                continue
            self.assertEqual(r["rua_calls"], "2")
            step = int(r["decision_step"])
            self.assertEqual(step - int(r["first_affected"]), int(r["delay_steps"]))
            for column in ("p90_previous_ratio", "p90_ratio"):
                self.assertGreater(float(r[column]), 1)
            for column in ("forward_score", "reverse_score"):
                self.assertTrue(0 < float(r[column]) <= 1)
            agreed = r["forward_tool"] == r["reverse_tool"]
            self.assertEqual(r["executed_tool"], r["forward_tool"] if agreed else "")
            self.assertEqual(int(r["tool_steps"]), 10 if agreed else 0)
            self.assertEqual(step + int(r["tool_steps"]), int(r["handback_step"]))

    def test_visual_monitor_rejects_misaligned_measurements(self):
        data = build_monitor.read()
        traces = data["traces"]
        self.assertEqual(sum(len(t["checks"]) for t in traces), 106)
        for defect, message in (("clock", "prediction time"), ("patches", "percentile"),
                                ("decision", "signals"), ("menu", "Menu is not reversed")):
            trace = deepcopy(traces[4])
            point = trace["checks"][-1]
            if defect == "clock":
                point["due"] += 1
            elif defect == "patches":
                point["patches"] = "A" * 768
            elif defect == "decision":
                point["route"] = "C"
            else:
                left, _, right = trace["votes"][1]
                left["tool"], right["tool"] = right["tool"], left["tool"]
            with self.subTest(defect=defect), self.assertRaisesRegex(ValueError, message):
                build_monitor.validate(trace, trace["pair"], data["p90Limit"])

    def test_corrupt_demo_metadata(self):
        sample = build_demo.read_payload()
        sample["config"]["cases"]["shift-1"]["frame"] += 1
        with self.assertRaisesRegex(ValueError, "Unexpected recording"):
            build_demo.check_payload(sample)


if __name__ == "__main__":
    unittest.main()
