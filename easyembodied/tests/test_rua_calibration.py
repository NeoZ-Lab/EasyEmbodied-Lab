"""Pure-Python checks of disjoint layouts, fitted cutoffs, order swaps and offline replay."""
import base64
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from easyembodied.records import digest
from easyembodied.rua_calibration.engine import load_queue, queue_for
from easyembodied.rua_calibration.plan import (ARMS, DEV_FORCES, LAYOUTS, METHODS, WEIGHTS, actions,
                                                cases, choose, fit, freeze, manifest, probabilities,
                                                protocol, visible)
from easyembodied.rua_calibration.report import contrast, report
from easyembodied.rua_study.study import file_hash, read, write
from easyembodied.tests.test_rua_study import pair, save_lines, synthetic_row


def fake_development():
    rows = []
    for seed in range(8000, 8012):
        for i, force in enumerate(DEV_FORCES):
            row = synthetic_row(i)
            names = [a + "_" + o for a in ARMS for o in ("mean", "normal", "reverse")]
            values = {k: .2 + .2 * i for k in (*names, "jepa", "visual")}
            rows.append(dict(id=f"pulse-{seed}-{force}", layout=seed, family=str(seed), values=values,
                             start=f"{seed}-{i}", wrist=f"dev-{seed}", observation=f"old-{seed}-{i}",
                             utility={k: p["utility"] for k, p in row["outcomes"].items()},
                             ok={k: p["ok"] for k, p in row["outcomes"].items()}))
    return dict(model=WEIGHTS, cases=rows, files={})


def fake_test():
    rows = []
    for i, (seed, force) in enumerate(cases()):
        r = synthetic_row((i % 5) % 3)
        img = base64.b64encode(bytes([seed % 256]) * 47**2).decode()
        obs = dict(r["observation"], wrist_rgb332=[img, img])
        r.update(id=f"pulse-{seed}-{force}", reset_seed=seed, force_n=force, family=str(seed),
                 wrist_sha256=digest(obs["wrist_rgb332"]), observation=obs, observation_sha256=digest(obs),
                 frozen=freeze(obs))
        rows.append(r)
    return rows


class CalibratedOrder(unittest.TestCase):
    def test_every_layout_and_force_is_held_together(self):
        panel = cases()
        self.assertEqual((len(panel), len(set(panel))), (120, 120))
        self.assertTrue(set(LAYOUTS).isdisjoint(range(8000, 8012)))
        self.assertEqual([n for seed, n in panel if seed == 8200], [0, .4, .55, .7, 1.35])
        dev = fake_development()
        with self.assertRaisesRegex(ValueError, "development"):
            protocol(dict(dev, cases=dev["cases"][:-1]))

    def test_fit_preserves_constants_and_handles_equal_utility(self):
        def example(score, check, reuse):
            return dict(values={"signal": score}, utility=dict(inspect=check, reuse=reuse),
                        ok=dict(inspect=True, reuse=True))

        fit_all = fit([example(.2, 1, 0), example(.6, 1, 0)], "signal")
        self.assertEqual(fit_all["threshold"], -1)
        self.assertEqual(choose(0, fit_all["threshold"]), "inspect")
        mixed = fit([example(.2, .8, .8), example(.6, 1., 0.)], "signal")
        self.assertAlmostEqual(mixed["threshold"], .4)
        self.assertEqual(mixed["checks"], 1)
        self.assertEqual(choose(.4, .4), "reuse")
        fit_none = fit([example(.3, .8, .8), example(.3, .8, .8)], "signal")
        self.assertEqual((fit_none["checks"], fit_none["candidates"]), (0, 2))

    def test_swap_and_tie_with_hidden_fields(self):
        obs = synthetic_row(1)["observation"]
        inp = visible(obs)
        self.assertEqual(set(inp), set(ARMS))
        self.assertEqual(inp, visible(dict(obs, force=1.35, seed=8223, branch="inspect", score=2000)))
        cuts = protocol(fake_development())["fits"]
        for x, y in ((.9, .2), (.3, .7), (.5, .5), (.6, .5)):
            q = {k: pair(e, x, y) for k, e in inp.items()}
            q2 = {k: pair(e, y, x) for k, e in inp.items()}
            first, second = actions(obs, q, cuts), actions(obs, q2, cuts)
            self.assertEqual(set(first), set(METHODS))
            for name in ARMS:
                self.assertEqual(probabilities(q[name])["mean"], (x + y) / 2)
                for k in ("strict", "mean_05", "mean_fit"):
                    self.assertEqual(first[name + "_" + k], second[name + "_" + k])
                if x == y == .5:
                    self.assertEqual(first[name + "_normal"], "reuse")
                    self.assertEqual(first[name + "_reverse"], "inspect")
                    self.assertEqual(first[name + "_mean_05"], "reuse")
                if y == .5:
                    self.assertEqual(first[name + "_strict"], "reuse")
        self.assertEqual(first, actions(dict(obs, outcomes="hidden", model_id=9999), q, cuts))

    def test_no_overlapping_observations_or_crossed_branches(self):
        dev = fake_development()
        rows = fake_test()
        queue = queue_for(rows, dev)
        self.assertLess(len(queue), 3 * len(rows))
        for field in ("wrist", "family", "observation", "start"):
            other = fake_development()
            key = {"wrist": "wrist_sha256", "observation": "observation_sha256"}.get(field, field)
            other["cases"][0][field] = rows[0][key]
            with self.assertRaisesRegex(ValueError, "overlap"):
                queue_for(rows, other)
        rows[0]["outcomes"]["reuse"]["start"] = "wrong"
        with self.assertRaisesRegex(ValueError, "Invalid outcome"):
            queue_for(rows, dev)

    def test_paired_rescue_and_harm_are_separate(self):
        rows = [dict(synthetic_row(i), actions={"x": "inspect", "y": "reuse"}) for i in range(3)]
        d = contrast(rows, "x", "y", dict(seed=773, repeats=8))
        self.assertEqual(d["wins"], [rows[1]["id"]])
        self.assertEqual(d["losses"], [rows[2]["id"]])
        self.assertEqual(d["success95"], [0., 0.])
        self.assertEqual(len(d["changed"]), 3)

    def test_cpu_only_end_to_end_and_tamper_detection(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            dev, rows = fake_development(), fake_test()
            spec = protocol(dev)
            queue = queue_for(rows, dev)
            save_lines(root / "requests.jsonl", queue)
            # The worker can run without any labels or fitted thresholds present.
            elsewhere = root / "saved"
            save_lines(elsewhere, rows)
            meta = dict(manifest=digest(spec), sources=digest(spec["sources"]), cases=len(rows),
                        files={}, physics=file_hash(elsewhere), distinct_inputs=len(queue),
                        requests=file_hash(root / "requests.jsonl"))
            write(root / "collection.json", meta)
            self.assertEqual(load_queue(root), (queue, meta))
            elsewhere.rename(root / "physics.jsonl")
            write(root / "manifest.json", spec)
            write(root / "development.json", dev)
            ready = dict(status="ready", model_sha256=WEIGHTS, files={}, batch=False, warmup=2, device="synthetic",
                         worker_sha256=spec["sources"]["easyembodied/rua_local.py"],
                         prompt_code_sha256=spec["sources"]["playground/cup_infer.py"])
            replies = [pair(item["evidence"], .31, .62) for item in queue]
            save_lines(root / "votes.jsonl", [ready, *replies])
            # Use the real grouped estimator with fewer draws for this synthetic test.
            from easyembodied.intervention.evaluation import grouped_interval
            with patch("easyembodied.rua_calibration.report.grouped_interval",
                       side_effect=lambda sample, values, repeats, seed: grouped_interval(sample, values, 4, seed)):
                self.assertEqual(report(root), report(root, True))
            summary = read(root / "summary.json")
            self.assertEqual(summary["resources"]["measured_forwards"], 2 * len(queue))
            self.assertEqual(summary["all"]["orders"]["blind"]["raw_split"], 120)
            self.assertEqual(summary["unseen"]["methods"]["reuse"]["n"], 72)
            for card in read(root / "card.json")["cards"]:
                self.assertTrue(all(len(r) == len(card["columns"]) for r in card["rows"]))
            with self.assertRaisesRegex(ValueError, "already exists"):
                report(root)
            with (root / "votes.jsonl").open("a") as out:
                print("{}", file=out)
            with self.assertRaisesRegex(ValueError, "files changed"):
                report(root, True)
            broken = root / "manifest.json"
            broken.rename(root / "earlier.json")
            write(broken, dict(spec, fits={}))
            with self.assertRaisesRegex(ValueError, "fit or sources"):
                manifest(root)


if __name__ == "__main__":
    unittest.main()
