"""Check the offline allocation diagnostic against exhaustive small panels. Author ZZH."""
from itertools import combinations, product
from statistics import fmean
import unittest

from easyembodied.amma.matched import replay


FEE = 0.05


def panel(chosen, late=()):
    def decision(query, expired=False):
        return dict(queried=query, charged=FEE if query else 0., late=expired, cheap=dict(action="reuse"),
                    candidate=dict(action="inspect") if query else None,
                    action="inspect" if query and not expired else "reuse")

    return [dict(id=str(i), decisions=dict(surface_never=decision(False),
                                          surface_always=decision(True, i in late),
                                          surface_adaptive=decision(i in chosen)),
                 outcomes=dict(reuse=dict(ok=i < 8, utility=float(i < 8)),
                               inspect=dict(ok=i >= 3, utility=float(i >= 3) - i / 100)))
            for i in range(12)]


def score(rows, calls):
    paths = [r["outcomes"]["inspect" if i in calls else "reuse"] for i, r in enumerate(rows)]
    return (sum(p["utility"] for p in paths) - len(calls) * FEE) / len(rows), sum(p["ok"] for p in paths)


class MatchedTests(unittest.TestCase):
    def test_exact_expectations_match_enumeration(self):
        chosen = [1, 8]
        rows = panel(chosen)
        result = replay(rows, "surface", FEE, draws=2000)
        actual, successful = score(rows, chosen)
        for mode, candidates in [("same_blocks", [(0, 2)]), ("random_blocks", combinations(range(3), 2))]:
            control = result[mode]
            outcomes = [score(rows, (4 * i + x, 4 * j + y)) for i, j in candidates
                        for x, y in product(range(4), repeat=2)]
            expected, successes = map(fmean, zip(*outcomes))
            self.assertEqual(control["calls"], 2)
            self.assertAlmostEqual(control["mean_u"], expected)
            self.assertAlmostEqual(control["successes"], successes)
            self.assertAlmostEqual(control["adaptive_minus_expected"]["mean_u"], actual - expected)
            self.assertAlmostEqual(control["adaptive_minus_expected"]["successes"], successful - successes)
            self.assertAlmostEqual(control["sampled_gap"]["mean_u"], actual - expected, delta=.005)

    def test_expired_always_uses_paid_fallback_and_flags_mismatch(self):
        rows = panel([8], late=[8, 9, 10, 11])
        result = replay(rows, "surface", FEE, draws=10)
        self.assertEqual(result["expiry_mismatch_ids"], ["8"])
        self.assertEqual(result["always_late_ids"], ["8", "9", "10", "11"])
        self.assertEqual(result["adaptive"]["successes"], 9)
        self.assertEqual(result["adaptive_reusing_always"]["successes"], 8)
        self.assertAlmostEqual(result["same_blocks"]["mean_u"], (8 - FEE) / 12)
        self.assertEqual(result["same_blocks"]["late_calls"], 1)
        self.assertAlmostEqual(result["random_blocks"]["late_calls"], 1 / 3)
        rows[8]["decisions"]["surface_always"]["action"] = "inspect"
        with self.assertRaisesRegex(ValueError, "fallback"):
            replay(rows, "surface", FEE, draws=1)

    def test_no_calls_and_fully_occupied_blocks(self):
        result = replay(panel([]), "surface", FEE, draws=3)
        self.assertEqual(result["same_blocks"], result["random_blocks"])
        self.assertEqual(result["same_blocks"]["calls"], 0)
        self.assertEqual(result["same_blocks"]["sampled_gap"]["central95"], [0., 0.])
        full = replay(panel([0, 7, 9]), "surface", FEE, draws=3)
        self.assertEqual(full["same_blocks"]["mean_u"], full["random_blocks"]["mean_u"])

    def test_reject_partial_block_overuse_and_changed_fee(self):
        for rows, fee in [(panel([])[:-1], FEE), (panel([1, 2]), FEE), (panel([3]), 0.)]:
            with self.assertRaises(ValueError):
                replay(rows, "surface", fee, draws=2)
