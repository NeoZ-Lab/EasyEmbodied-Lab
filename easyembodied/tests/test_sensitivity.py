"""Small offline counterexamples for the quota replay. Author ZZH."""
from itertools import permutations
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from easyembodied.amma import sensitivity as study


def fixture():
    table = {k: dict(table=[mode] * 12, prep=cost)
             for k, mode, cost in (("buy", "J", .4), ("stay", "L", 0.), ("cut", "T", 0.))}
    spec = dict(tables={b: table for b in study.PAIRS}, threshold=1., query_fee=.1,
                eligible=["buy", "stay"], winner="buy", selection_u=dict(buy=.175, stay=.1, cut=.175))
    rows = []
    for i in range(4):
        d = dict(queried=True, late=False, cheap=dict(delta=0., action="reuse"), ratio=2., action="inspect")
        decisions = {}
        for b in study.PAIRS:
            decisions[b + "_always"] = decisions[b + "/always"] = d
            decisions[b + "/buy"] = dict(queried=i == 0, late=False, mode="J" if not i else "L",
                                         charged=.2 if not i else .1, action="inspect" if not i else "reuse")
        rows.append(dict(observation=dict(displacement_mm=0.), decisions=decisions,
                         outcomes=dict(reuse=dict(utility=.1, ok=False),
                                       inspect=dict(utility=.5 if not i else 0., ok=not i))))
    return rows, spec


class OrderSensitivity(unittest.TestCase):
    def test_quota_has_no_carryover(self):
        self.assertEqual(list(study.admitted(range(12), [False] * 4 + [True] * 8)), [4, 8])
        with self.assertRaisesRegex(ValueError, "Partial"):
            list(study.admitted(range(3), [True] * 3))

    def test_all_orders_and_costs(self):
        rows, spec = fixture()
        route = study.prepare(rows, spec, "surface", "buy", test=True)
        for order in permutations(range(4)):
            result = study.evaluate(route, order)
            self.assertEqual(result["calls"], 1)
            self.assertEqual(result["inspections"], 1)
            self.assertEqual(result["successes"], int(order[0] == 0))
            self.assertAlmostEqual(result["mean_u"], .075 if not order[0] else -.05)
            self.assertAlmostEqual(result["delta_net"], result["mean_u"] - .1)

    def test_horizon_can_reverse_ranking(self):
        rows, spec = fixture()
        result = study.ranking(rows, spec, "cut", 12, [range(4), *permutations(range(4))])
        self.assertEqual(result["0"]["wins"], {"buy": 6, "stay": 18})
        self.assertEqual(result["4"]["wins"], {"buy": 0, "stay": 24})
        self.assertEqual(result["12"]["winner"], "buy")
        self.assertEqual(result["4"]["winner"], "stay")
        self.assertEqual(spec["winner"], "buy")
        spec["selection_u"]["buy"] += .01
        with self.assertRaisesRegex(ValueError, "ranking"):
            study.ranking(rows, spec, "cut", 12, [range(4)])

    def test_threshold_uses_the_recorded_ratio(self):
        rows, spec = fixture()
        rows[0]["decisions"]["depth_always"]["ratio"] = spec["threshold"]
        route = study.prepare(rows, spec, "depth", "cut")
        result = study.evaluate(route, range(4))
        self.assertEqual((result["calls"], result["inspections"]), (1, 0))
        self.assertAlmostEqual(result["delta_net"], -.025)

    def test_reject_changed_history_and_unknown_timing(self):
        rows, spec = fixture()
        rows[1]["decisions"]["depth/buy"]["charged"] = 0.
        with self.assertRaisesRegex(ValueError, "route"):
            study.prepare(rows, spec, "depth", "buy", test=True)
        rows[2]["decisions"]["surface_always"]["late"] = True
        with self.assertRaisesRegex(ValueError, "expiry"):
            study.prepare(rows, spec, "surface", "buy")

    def test_no_overwriting(self):
        with TemporaryDirectory() as tmp:
            args = [token for key in ("cpu", "fit", "planning") for token in ("--" + key, tmp)]
            with self.assertRaisesRegex(ValueError, "new output"):
                study.main([*args, "--out", tmp])
            with self.assertRaisesRegex(ValueError, "sealed"):
                study.main([*args, "--out", str(Path(tmp) / "child")])
            self.assertEqual(list(Path(tmp).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
