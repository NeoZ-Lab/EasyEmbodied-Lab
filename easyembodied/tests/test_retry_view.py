"""CPU-only checks for the silent contact viewer. Author ZZH."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from easyembodied.workbench import retry_view as viewer


def stream(seen, release):
    """Only one anonymous switch is active. No performance or controller is generated."""
    width = len(viewer.MIDI)
    active = [1] + [0] * (width - 1)
    idle = [0] * width
    rows = []
    for tick in range(1, viewer.FIRST_ONSET + 3):
        age = tick - viewer.FIRST_ONSET
        contact = seen and age == 1
        event = dict(tick=tick, phase=2, key=0, seen=seen,
                     action="release" if release else "keep", release_probability=.95 if release else .05)
        obs = dict(angle_rad=[.036 if contact else .018] + [0.] * (width - 1),
                   previous=active if age > 0 else idle, current=0 if age >= 0 else None,
                   phase=age if age >= 0 else None)
        rows.append(dict(observation=obs, proposal=active, gate=event if age == 2 else None,
                         intent=idle if age == 2 and release else active))
    return rows + [{}]


class RetryViewerTests(unittest.TestCase):
    def test_equal_age_contact_and_clock(self):
        for seen in (False, True):
            event = viewer.decisions(stream(seen, seen), 8, "rule", True)[0]
            self.assertEqual(event, dict(seen=seen, age=2, stop=seen))
            self.assertTrue(viewer.decisions(stream(seen, True), 8, "clock", True)[0]["stop"])
            self.assertFalse(viewer.decisions(stream(seen, False), 8, "gru", True)[0]["stop"])

    def test_no_opportunity_is_not_a_keep(self):
        rows = stream(False, False)
        rows[-2]["observation"]["previous"] = [0] * len(viewer.MIDI)
        with self.assertRaisesRegex(ValueError, "Eligibility"):
            viewer.decisions(rows, 8, "gru", True)
        rows[-2]["gate"] = None
        self.assertEqual(viewer.decisions(rows, 8, "gru", True), {})

    def test_wrong_history_and_impossible_action(self):
        rows = stream(True, True)
        invalid = deepcopy(rows)
        invalid[-2]["gate"]["seen"] = False
        with self.assertRaisesRegex(ValueError, "observation"):
            viewer.decisions(invalid, 8, "ppo-17", True)
        rows[-2]["gate"]["release_probability"] = .1
        with self.assertRaisesRegex(ValueError, "actor"):
            viewer.decisions(rows, 8, "ppo-17", True)
        with self.assertRaisesRegex(ValueError, "baseline"):
            viewer.decisions(stream(False, True), 8, "rule", True)

    def test_repeat_and_late_contact_are_different(self):
        with patch.object(viewer, "MIDI", ("switch",)):
            result = dict(onsets=[[10, "switch"], [12, "switch"]], tp=1, fp=1, fn=0,
                          f1=.6667, fall=False, ok=False)
            hits, f1 = viewer.contacts([[10, 0]], result)
            self.assertEqual((hits, f1), ({0}, 2/3))
            result.update(onsets=[[13, "switch"]], tp=0, fp=1, fn=1, f1=0)
            self.assertEqual(viewer.contacts([[10, 0]], result), (set(), 0))
            result.update(f1=1.)
            with self.assertRaisesRegex(ValueError, "F1"):
                viewer.contacts([[10, 0]], result)

    def test_silent_self_contained_template(self):
        payload = {"rows": ["</script><script>bad()</script>"]}
        page = viewer.render(payload).decode()
        for bad in ("<script>bad()", "http://", "https://", "<video", "<audio", "<iframe", "AudioContext"):
            self.assertNotIn(bad, page)
        for value in ("Author ZZH", "作者 ZZH", "纯时钟", "Contact or timeout", "Recorded replay"):
            self.assertIn(value, page)
        self.assertEqual(json.loads(page.split('id="records">')[1].split("</script>")[0]), payload)

    def test_verification_is_read_only(self):
        with TemporaryDirectory() as tmp, patch.object(viewer, "build", return_value={"rows": []}), \
                patch("builtins.print"):
            args = ["--study", tmp]
            viewer.main(args)
            path = Path(tmp) / "index.html"
            start = path.stat().st_mtime_ns
            viewer.main(args + ["--verify"])
            self.assertEqual(path.stat().st_mtime_ns, start)
            with self.assertRaises(FileExistsError):
                viewer.main(args)
            path.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "Page differs"):
                viewer.main(args + ["--verify"])
            self.assertEqual(path.read_bytes(), b"changed")
