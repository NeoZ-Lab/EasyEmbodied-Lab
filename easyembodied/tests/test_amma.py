"""Offline admission, price and cutoff checks plus an optional physics parity check."""
from copy import deepcopy
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from easyembodied.amma import advisor, cpu, routing, study
from easyembodied.amma.ballot import ballot
from easyembodied.amma.opportunity import fork
from easyembodied.config import EXAMPLES, read_config
from easyembodied.records import encode
from easyembodied.rua_local import digest
from tools import check_parity


class GateTests(unittest.TestCase):
    def setUp(self):
        self.p = read_config(study.PLAN)
        self.models = {k: {"sha256": k * 8} for k in ("surface", "joint", "depth", "pair")}
        self.g = routing.uncalibrated(self.p, self.models)
        self.g["routes"]["surface"] = dict(bins={"1": dict(n=10, gain=.02)}, margin=.03)
        self.g["fee"] = .002

    def test_grid_disjoint_and_balanced(self):
        upstream = read_config(EXAMPLES / "intervention.json")
        study.validate(self.p, upstream)
        for kind, sizes in (("cpu", (648, 624)), ("rua", (96, 96))):
            cal, test = (study.cases(self.p, key, kind) for key in study.SPLITS)
            self.assertEqual((len(cal), len(test)), sizes)
            self.assertEqual(len(set(cal + test)), sum(sizes))
            self.assertFalse({k for k, _ in cal} & {k for k, _ in test})
        for bad in (dict(calibration=[3000, 3100]), dict(calibration=[5200, 5248]),
                    dict(query_quota=.5), dict(bin_mm=0), dict(unseen_n=[.25]),
                    dict(rua=dict(self.p["rua"], lead_ticks=0)), dict(forces_n=[0, True])):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                study.validate(dict(self.p, **bad), upstream)

    def test_prior_and_eligibility(self):
        table = routing.bins([(1.99, 1.), (2, .02), (2.01, -.01)], 2, 8)
        self.assertAlmostEqual(routing.expected(table, 2, 2), .001)
        self.assertEqual(routing.expected(table, 8, 2), 0.)
        for policy, allowed, mm, delta, q in [
            ("never", True, 2.01, 0., False), ("fixed", False, 2.01, .1, False),
            ("always", False, 2.01, .1, True), ("adaptive", False, 2.01, .1, False),
            ("adaptive", True, 2.01, .1, True), ("adaptive", True, 1.99, .1, False),
            ("margin", True, 2.01, -.03, True), ("margin", True, 2.01, .031, False)]:
            self.assertIs(routing.decide(self.g, "surface", policy, allowed, delta, mm)[0], q)
        self.g["fee"] = .02
        self.assertFalse(routing.decide(self.g, "surface", "adaptive", True, 0., 2)[0])

    def test_hash_and_parent_check(self):
        with TemporaryDirectory() as tmp:
            target = Path(tmp) / "gate.json"
            target.write_text(encode(routing.seal(self.g)))
            routing.load_gate(target, self.models)
            with self.assertRaisesRegex(ValueError, "changed"):
                routing.load_gate(target, dict(self.models, pair={"sha256": "x"}))
            target.write_text(encode(dict(routing.seal(self.g), fee=0.)))
            with self.assertRaisesRegex(ValueError, "changed"):
                routing.load_gate(target, self.models)

    def test_route_charges_expired_call_without_acting_on_it(self):
        pred = lambda m, o: dict(delta=-.5, action="reuse" if o.ratio is None else "inspect")
        cue = SimpleNamespace(observed=SimpleNamespace(displacement_mm=2.1, ratio=None),
                              query=Mock(return_value=(SimpleNamespace(ratio=13.), [1], .8)))
        with patch.object(routing, "predict", pred):
            for policy, dt, action, fee, source in [
                ("never", 1, "reuse", 0., "surface"), ("adaptive", 40, "inspect", .002, "joint"),
                ("adaptive", 41, "reuse", .002, "surface")]:
                with patch.object(routing, "perf_counter_ns", side_effect=[0, 10000, dt * 10**6]):
                    d = routing.route(self.models, self.g, "surface", cue, policy)
                self.assertEqual((d["action"], d["charged"], d["source"]), (action, fee, source))
                self.assertEqual(d["late"], dt > 40)
            self.assertEqual(cue.query.call_count, 2)
            self.assertEqual(d["candidate"]["action"], "inspect")

    def test_competing_streams_consume_separate_quotas(self):
        def physical(seed, force, commit):
            obs = SimpleNamespace(displacement_mm=force, ratio=None)
            cue = SimpleNamespace(observed=obs, query=lambda: (SimpleNamespace(ratio=1.), [1], .1))
            return {"decisions": commit(cue)}

        grid = list(enumerate([0., 2.5, 2.7, 3.]))
        with patch.object(cpu, "fork", physical), patch.object(cpu, "_models", self.models, create=True), \
                patch.object(routing, "predict", return_value=dict(delta=0., action="reuse")):
            rows = cpu._block((grid, self.g, routing.POLICIES, 811))
        for policy, wanted in [("fixed", [0]), ("margin", [0]), ("adaptive", [1]),
                               ("always", [0, 1, 2, 3]), ("never", [])]:
            calls = [i for i, r in enumerate(rows) if r["decisions"]["surface_"+policy]["queried"]]
            self.assertEqual(calls, wanted)
        self.assertFalse(any(r["decisions"]["depth_adaptive"]["queried"] for r in rows))


class AdvisoryTests(unittest.TestCase):
    def setUp(self):
        self.req = dict(id="one", evidence={"lead_ticks": 12, "peak": 7.})
        vote = dict(tool="inspect", scores=dict(reuse=.2, inspect=.8))
        self.answer = dict(id="one", digest=digest(self.req["evidence"]), model_sha256="xyz",
                           mode="jepa", status="ok", batch=False, lead_ticks=12, runs=[vote, deepcopy(vote)],
                           normal="inspect", reverse="inspect", tool="inspect")

    def test_reject_stale_id_wrong_digest_model_and_wrong_order(self):
        self.assertEqual(ballot(self.req, self.answer, "xyz"), "inspect")
        for edit in (dict(id="old"), dict(digest="other"), dict(model_sha256="zzz"),
                     dict(reverse="reuse"), dict(status="failed"), dict(lead_ticks=11),
                     dict(batch=True), dict(runs=[{}, {}])):
            self.assertEqual(ballot(self.req, dict(self.answer, **edit), "xyz"), "invalid")
        bad = deepcopy(self.answer)
        bad["runs"][1]["scores"] = {"reuse": .5, "inspect": .5}
        self.assertEqual(ballot(self.req, bad, "xyz"), "tie")
        bad["runs"][1] = dict(tool="reuse", scores={"reuse": .7, "inspect": .3})
        bad.update(reverse="reuse", tool="fallback")
        self.assertEqual(ballot(self.req, bad, "xyz"), "conflict")

    def test_timeouts_have_precedence_and_late_answer_cannot_override(self):
        self.assertEqual(advisor.resolve("reuse", False, None, 480), ("reuse", "save"))
        self.assertEqual(advisor.resolve("reuse", True, None, 480), ("reuse", "expired"))
        for ms in (479, 480, 481):
            for vote in ("inspect", "tie", "conflict", "invalid"):
                d = advisor.resolve("reuse", True, dict(verdict=vote, received_ms=ms), 480)
                if ms > 480:
                    self.assertEqual(d, ("reuse", "expired"))
                elif vote == "inspect":
                    self.assertEqual(d, ("inspect", "agreed"))
                else:
                    self.assertEqual(d, ("reuse", vote))

    def test_no_double_charge_for_parallel_movement(self):
        p = read_config(study.PLAN)
        local = dict(action="reuse", cheap={}, ms=.04)
        for ms, extra in [(450, 0.), (480, 0.), (1480, .004)]:
            receipt = dict(verdict="inspect", received_ms=ms)
            row = dict(early=dict(receipt=receipt, deadline_ms=480), decisions={"local": local})
            diag = advisor.blocking(row, p)
            self.assertAlmostEqual(diag["charged"], .006 + extra)
            self.assertEqual(diag["action"], "inspect")
            self.assertEqual(row["decisions"]["local"]["action"], "reuse")


class Physics(unittest.TestCase):
    def test_on_demand_monitor_matches_old_path(self):
        if reason := check_parity.unavailable("panda"):
            self.skipTest(reason)
        from panda_lab import experiment
        from easyembodied.intervention.collect import trial
        previous = experiment.configure()
        self.addCleanup(experiment.configure, previous)
        before = trial(447, 1.06)
        calls = []

        def cue(x):
            self.assertIsNone(x.observed.ratio)
            obs, signals, ms = x.query()
            self.assertEqual(len(signals), 19)
            self.assertEqual(signals[-1]["tick"], obs.history[-1].tick)
            self.assertEqual(signals[-1]["command"], obs.history[-1].tick-2)
            self.assertGreater(ms, 0)
            calls.append(obs)
            return {"check": {"action": "inspect"}}

        row = fork(447, 1.06, cue, early=cue, draw=True)
        self.assertEqual([o.history[-1].tick for o in calls], [60, 72])
        self.assertNotEqual(calls[0].ratio, calls[1].ratio)
        self.assertGreater(calls[1].ratio, 6.)
        obs = asdict(calls[1])
        obs["prompt_peak"] = before["observation"]["prompt_peak"]
        self.assertEqual(encode(obs), encode(before["observation"]))
        self.assertEqual(row["start"], before["start"])
        for key, path in row["outcomes"].items():
            self.assertEqual(path["final"], before["outcomes"][key]["final"])
            self.assertEqual([f["f"] for f in path["frames"]], list(range(path["end"]+1)))
