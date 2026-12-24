"""Offline invariants for the input diagnostic. Fixtures are synthetic. Author ZZH."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from easyembodied.vla_inputs.audit import GROUPS, aggregate, contrast, pool, scores, verify_probes
from easyembodied.vla_inputs.protocol import BANDS, BLACK, NOISE, PROMPTS, VARIANTS, instruction, masks, plan, seed
from easyembodied.vla_inputs.report import bundle, cards
from easyembodied.vla_study.protocol import digest, plan as closed_plan

STATS = {"action": {"std": [1.] * 7, "mean": [0.] * 7}}


def block(last=0., first=0.):
    return [[first, 0., 0., 0., 0., 0., last] for _ in range(50)]


def fixture():
    spec = plan()["runs"][0]
    sensors = [digest("front"), digest("wrist")]
    frame = dict(normalized_state=[0.] * 8, image_sha256=sensors, noise_sha256=digest(spec["noise_base"]),
                 chunk=block(), action=block()[0])
    probes = {}
    for v in VARIANTS:
        prompt = instruction(spec["suite"], v)
        n = 3 if v == "swap_text" else 2 if prompt else 1
        noise = seed(spec, 0, v)
        probes[v] = dict(normalized_state=[0.] * 8, select_ms=1., prompt=prompt, noise_seed=noise,
                         noise_sha256=digest(noise), model_action=block()[0], chunk=block(), command=block(),
                         image_sha256=[BLACK if hide else image for hide, image in zip(masks(v), sensors, strict=True)],
                         tokens=[1] * n + [0] * (48 - n), attention=[True] * n + [False] * (48 - n))
    return spec, [frame, {}], probes


class VLAInputs(unittest.TestCase):
    def test_fixed_protocol(self):
        self.assertEqual(digest(plan()), "78d94918680f9d196fb193750b589a91cc0cebc1a6b90a9f2d004207cb6d3a73")
        self.assertEqual(len(plan()["runs"]), 8)
        self.assertEqual(plan()["ticks"], [0, 30, 60])
        self.assertEqual(len(VARIANTS), 9)
        self.assertEqual(len(GROUPS), 7)
        self.assertEqual(len(plan(True)["runs"]), 1)
        self.assertFalse({s["case"] for s in plan()["runs"]} & {s["case"] for s in closed_plan()["runs"]})

    def test_swap_permutation(self):
        self.assertEqual({instruction(s, "swap_text") for s in PROMPTS}, set(PROMPTS.values()))
        for suite in PROMPTS:
            self.assertNotEqual(instruction(suite, "swap_text"), PROMPTS[suite])
            self.assertEqual(instruction(suite, "no_text"), "")
            self.assertEqual(instruction(suite, "front_black"), PROMPTS[suite])

    def test_seed_matching(self):
        unique = set()
        for spec in plan()["runs"]:
            for t in plan()["ticks"]:
                base = seed(spec, t, "replay")
                for v in VARIANTS:
                    value = seed(spec, t, v)
                    self.assertEqual(value == base, v not in NOISE)
                    unique.add(value)
        self.assertEqual(len(unique), 96)

    def test_first_and_tenth_are_distinct(self):
        base = block(-1.)
        other = block(-1.)
        other[9][-1] = 1.
        other[10][0] = 7.
        comparisons = {k: contrast(base, other, *window) for k, window in BANDS.items()}
        self.assertEqual(comparisons["first"]["mae"], 0)
        self.assertEqual(comparisons["tenth"]["flip"], 1)
        self.assertEqual(comparisons["prefix10"]["flip"], .1)
        self.assertAlmostEqual(comparisons["prefix10"]["mae"], 2 / 70)
        self.assertEqual(comparisons["prefix10"]["arm_mae"], 0)
        self.assertAlmostEqual(comparisons["full50"]["mae"], 9 / 350)
        self.assertAlmostEqual(comparisons["full50"]["arm_mae"], 7 / 300)
        with self.assertRaises(ValueError):
            contrast(base, other, 0, 51)

    def test_positive_boundary_and_no_clipping(self):
        self.assertEqual(contrast(block(), block(-1.), 0, 1)["flip"], 0)
        self.assertEqual(contrast(block(), block(.01), 0, 1)["flip"], 1)
        self.assertEqual(contrast(block(2.), block(-2.), 0, 1)["axis_mae"][6], 4)

    def test_weight_draws_then_frames_then_starts(self):
        _, _, probes = fixture()
        quiet = scores(probes)
        for n, k in enumerate(NOISE):
            probes[k]["command"] = block(first=(n + 1) * 7)
        loud = scores(probes)
        self.assertEqual(loud["noise"]["first"]["mae"], 2)
        values = pool([pool([quiet]), pool([loud, loud, loud])])
        self.assertEqual(values["noise"]["first"]["mae"], 1)
        with self.assertRaises(ValueError):
            aggregate([])

    def test_exact_replay_and_negative_controls(self):
        spec, frames, probes = fixture()
        self.assertEqual(len(verify_probes(probes, spec, 0, frames, STATS, {})), 4)
        for key, value in (("normalized_state", [1.] * 8), ("image_sha256", [BLACK] * 2),
                           ("prompt", "changed"), ("noise_seed", 0), ("noise_sha256", digest("x")),
                           ("command", block(.1)), ("chunk", block(.1)), ("attention", [False] * 48),
                           ("select_ms", float("nan"))):
            changed = deepcopy(probes)
            changed["front_black"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                verify_probes(changed, spec, 0, frames, STATS, {})

    def test_no_aliased_tokens_or_noise(self):
        spec, frames, probes = fixture()
        altered = deepcopy(probes)
        for k in ("tokens", "attention"):
            altered["swap_text"][k] = probes["replay"][k]
        with self.assertRaises(ValueError):
            verify_probes(altered, spec, 0, frames, STATS, {})
        probes["noise_2"]["noise_sha256"] = probes["noise_3"]["noise_sha256"]
        with self.assertRaises(ValueError):
            verify_probes(probes, spec, 0, frames, STATS, {})

    def test_no_smoke_table(self):
        with self.assertRaises(ValueError):
            cards(dict(scope="smoke"))
        with self.assertRaises(ValueError):
            cards(dict(scope="open_loop", source_changes=["x"]))
        panels = cards(dict(scope="open_loop", source_changes=[], n_frames=1, n_starts=1,
                            scores=scores(fixture()[-1])))["cards"]
        self.assertEqual(len(panels), 2)
        self.assertTrue(all(len(row) == 5 for table in panels for row in table["rows"]))

    def test_source_bundle(self):
        with TemporaryDirectory() as directory, redirect_stdout(StringIO()):
            folder = Path(directory)
            bundle(folder / "a.zip")
            bundle(folder / "b.zip")
            self.assertEqual((folder / "a.zip").read_bytes(), (folder / "b.zip").read_bytes())
            with ZipFile(folder / "a.zip") as files:
                names = files.namelist()
                self.assertIn("smolvla-inputs/docs/vla-inputs.zh-CN.md", names)
                self.assertIn("smolvla-inputs/easyembodied/vla_study/runner.py", names)
                self.assertFalse(any(x.endswith((".png", ".safetensors", "summary.json")) for x in names))


if __name__ == "__main__":
    unittest.main()
