"""Offline checks for the standalone Fast-RUA threshold viewer. Author ZZH."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from easyembodied.workbench import rua_fit as viewer


def sample(a, b, *, failed=False):
    return dict(scores={"surface": [a, b]}, ok=[not failed, True],
                u=[-.256 if failed else .96, .935])


def evidence_case(test=True):
    paths = {k: dict(start="frame", realigns=0, violations=0, seconds=10, ok=True, utility=v)
             for k, v in (("inspect", .935), ("reuse", .96))}
    keys = dict.fromkeys(viewer.ARMS, "request")
    snapshot = dict(id="case", start="frame", tick=72, outcomes=paths, force_n=.4)
    ballot = dict(digest="request", status="ok", model_sha256="model",
                  runs=[dict(scores={"inspect": x}) for x in (.25, .75)])
    if test:
        vote = dict(input="request", scores=dict(normal=.25, reverse=.75, mean=.5))
    else:
        vote = dict(input_sha256="request", inspect_scores=[.25, .75])
    return dict(physics=[dict(**snapshot, reset_seed=8200, frozen=keys)], votes=[{}, ballot],
                replay=[dict(**snapshot, layout=8200, votes={k: deepcopy(vote) for k in viewer.ARMS})])


class ThresholdViewerTests(unittest.TestCase):
    def test_midpoint_and_equal_score(self):
        points = [sample(.125, .375), sample(.5, 1, failed=True)]
        fit = viewer.fit(points, "surface")
        self.assertEqual((fit["threshold"], fit["successes"], fit["checks"]), (.5, 2, 1))
        self.assertEqual(fit["curve"][-1]["checks"], 0)
        self.assertEqual(fit["candidates"], 3)

    def test_constant_action_can_win_even_when_scores_differ(self):
        points = [sample(.125, .375, failed=True), sample(.125, .625)]
        self.assertEqual(viewer.fit(points, "surface")["threshold"], -1)
        for row in points:
            row["u"] = [.9, .9]
        self.assertEqual(viewer.fit(points, "surface")["checks"], 0)

    def test_trace_repeated_inputs_and_both_formats(self):
        for test in (False, True):
            rows = viewer.panel(evidence_case(test), "model", test=test)
            self.assertEqual(rows[0]["scores"], dict.fromkeys(viewer.ARMS, [.25, .75]))
            self.assertEqual(rows[0]["u"], [.96, .935])

    def test_reject_wrong_branch_utility_or_unrounded_ballot(self):
        for key, value in (("start", "other"), ("utility", .99)):
            tree = evidence_case()
            tree["physics"][0]["outcomes"]["reuse"][key] = value
            with self.assertRaisesRegex(ValueError, "Branch"):
                viewer.panel(tree, "model", test=True)
        tree = evidence_case()
        tree["votes"][1]["runs"][0]["scores"]["inspect"] += 1e-8
        with self.assertRaisesRegex(ValueError, "Score"):
            viewer.panel(tree, "model", test=True)

    def test_inventory_and_hashes(self):
        with TemporaryDirectory() as tmp:
            directory = Path(tmp) / "run"
            directory.mkdir()
            for name in viewer.FILES:
                (directory / name).write_bytes(b"{}")
            index = directory / "hashes.json"
            index.write_text(json.dumps(dict.fromkeys(viewer.FILES, sha256(b"{}").hexdigest())))
            self.assertEqual(viewer.evidence(tmp, test=False)["manifest"], {})
            with self.assertRaisesRegex(ValueError, "inventory"):
                viewer.evidence(tmp, test=True)
            (directory / "physics.jsonl").write_bytes(b"{}\n")
            with self.assertRaisesRegex(ValueError, "Hash mismatch"):
                viewer.evidence(tmp, test=False)

    def test_portable_page_escapes_data_and_never_overwrites(self):
        payload = {"rows": ["</script><script>bad()</script>"]}
        with TemporaryDirectory() as tmp, patch.object(viewer, "build", return_value=payload) as build:
            out = Path(tmp) / "index.html"
            args = ["--study", tmp, "--out", str(out)]
            with patch("builtins.print"):
                viewer.main(args)
            build.assert_called_once_with(Path(tmp), Path(tmp) / "dev")
            page = out.read_text(encoding="utf-8")
            self.assertNotIn("<script>bad()", page)
            self.assertNotIn("<script src", page)
            self.assertIn("Author ZZH", page)
            self.assertIn("事后探索", page)
            self.assertEqual(json.loads(page.split('id="evidence">')[1].split("</script>")[0]), payload)
            with self.assertRaises(FileExistsError):
                viewer.main(args)
