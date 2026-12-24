"""Network-free scheduling contracts, from the menu to the action at the deadline."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from easyembodied.amma import live, planning, plans, remote, routing, transfer
from easyembodied.config import read_config
from easyembodied.workbench import lessons, planner


def ballot(text, **kwargs):
    reply = dict(model="x-1", choices=[dict(finish_reason="stop", message=dict(content=text))],
                 system_fingerprint="upstream-private")
    reply.update(kwargs)
    return reply


class Transport(unittest.TestCase):
    def ask(self, reply, **kwargs):
        client = Mock()
        client.exchange.return_value = (reply, {"status": 200, "ignore": "unlogged"})
        cfg = dict(baseline="x", candidates=["y"], timeout_s=20, max_tokens=30)
        record = remote.ask(client, cfg, "x", "unlogged", 1, ["reuse", "inspect"], **kwargs)
        client.exchange.assert_called_once()
        self.assertNotIn("unlogged", json.dumps(record))
        self.assertNotIn("upstream-private", json.dumps(record))
        return record

    def test_strict_numbers_and_no_explanations_or_hidden_text(self):
        self.assertEqual(remote.parse("<think> \n</think>\n[2,0,1]", 3, "LJT"), ["T", "L", "J"])
        for x in (None, "1", "[2,0]", "[2]", "[true]", "[1.0]", "[-1]", '["1"]', "[NaN]",
                  "<think>text</think>[1]", "OK\n[1]", "[0] " * 100, "[1] here"):
            with self.subTest(x=x), self.assertRaises(ValueError):
                remote.parse(x, 1, ["reuse", "inspect"])

    def test_identity_transport_completion_and_expiry(self):
        self.assertEqual(self.ask(ballot("[1]"))["choices"], ["inspect"])
        self.assertEqual(self.ask(ballot("[1]", model="xtra"))["status"], "identity")
        self.assertEqual(self.ask(ballot("[1]"), revision="x-2")["status"], "identity")
        self.assertEqual(self.ask(None)["status"], "transport")
        self.assertEqual(self.ask(ballot("unlogged"))["status"], "format")
        self.assertEqual(self.ask(ballot("[1]", choices=[]))["status"], "format")
        with patch.object(remote, "perf_counter_ns", side_effect=[0, 20_000_000_001]):
            expired = self.ask(ballot("[1]"))
            self.assertEqual((expired["status"], expired["choices"]), ("expired", None))

    def test_api_is_opt_in(self):
        with TemporaryDirectory() as tmp, patch.object(remote, "Gateway", side_effect=AssertionError):
            for stage in ("probe", "plan", "live"):
                with self.assertRaisesRegex(ValueError, "allow-api"):
                    planning.main([stage, "--out", tmp])
            for stage in ("verify", "transfer"):
                with self.assertRaisesRegex(ValueError, "allow-api"):
                    planning.main([stage, "--out", tmp, "--allow-api"])


class Routing(unittest.TestCase):
    def test_edges_and_empty_bins(self):
        self.assertEqual([plans.partition(d, 0) for d in (-.02, 0, .05, .06)], [0, 1, 2, 3])
        self.assertEqual([plans.partition(.01, x) for x in (4.99, 5., 14.99, 15.)], [2, 6, 6, 10])
        self.assertEqual(plans.empirical([dict(n=1, J=.08, T=0.)], .01), ["L"])
        for d, m in [(1, float("nan")), (float("inf"), 1), (0, -.001)]:
            with self.assertRaises(ValueError):
                plans.partition(d, m)

    def test_planner_layouts_do_not_overlap(self):
        cfg = read_config(planning.PLAN)
        meta = {"plan": {"calibration": [5000, 5072]}}
        plans._check(cfg, meta)
        for bad in ({"transfer": [5001, 5002]}, {"live": [6001, 6002]}, {"selection": [5047, 5072]}):
            with self.assertRaises(ValueError):
                plans._check(dict(cfg, **bad), meta)

    def test_order_disagreement_missing_support_and_changed_deployment(self):
        groups = [dict(n=1)] * (plans.N - 1) + [dict(n=0)]
        a = dict(status="ok", version="a", fingerprint="f", choices=["J"]*plans.N, ms=12)
        b = dict(a, choices=["T"] + a["choices"][1:])
        same = plans.reconcile(a, b, groups)
        self.assertEqual((same["table"][0], same["table"][1], same["table"][-1]), ("L", "J", "L"))
        self.assertEqual((same["splits"], same["valid"]), (1, True))
        for bad in ({"version": "b"}, {"status": "format"}, {"fingerprint": "other"}):
            merged = plans.reconcile(a, dict(b, **bad), groups)
            self.assertFalse(merged["valid"])
            self.assertEqual(merged["table"], ["L"]*plans.N)

    def test_expired_advice_still_costs_and_cannot_change_command(self):
        first = dict(action="reuse")
        spec = dict(query_fee=.001, tables=dict(depth=dict(name=dict(table=["J"], prep=1.))))
        self.assertEqual(transfer.pick(spec, "depth", "name", 0, False), ("J", 1.))
        self.assertEqual(transfer.pick(spec, "depth", "name", 0, True), ("L", 1.))
        for ms, expected in ((40., "inspect"), (40.0001, "reuse")):
            r = transfer.result(spec, "depth", first, "J", dict(action="inspect"), 2., 0, 1., 100, ms)
            self.assertEqual(r["action"], expected)
            self.assertAlmostEqual(r["charged"], .011)
        for ms, expected in ((480., "inspect"), (480.0001, "reuse")):
            receipt = dict(received_ms=ms, reply=dict(status="ok", choices=["inspect"]))
            self.assertEqual(live.decide(first, receipt, .006, 0)["action"], expected)
            self.assertEqual(live.decide(first, receipt, .006, 0, True)["action"], "inspect")
        self.assertEqual(live.decide(first, None, .006, 0)["source"], "surface")
        self.assertEqual(live.decide(first, dict(received_ms=1, reply=dict(status="format")), 1, 1)["reason"],
                         "invalid")

    def test_only_eligible_plans_compete_in_development(self):
        cfg = dict(baseline="x", candidates=["large", "small"], api_call_price=.005)
        g = [dict(n=2, J=0, T=0)] * 12
        spec = dict(groups={b: g for b in routing.PAIRS}, query_fee=.001, threshold=2.)
        rows = [dict(observation=dict(displacement_mm=8.), outcomes=dict(inspect=dict(utility=.94),
                    reuse=dict(utility=.91)), decisions={b+"_always": dict(cheap=dict(action="reuse", delta=-.1),
                    ratio=.9, late=False, action="inspect") for b in routing.PAIRS})]*4
        replies = {(b, k, i): dict(status="ok", version="v", choices=["J"]*12, ms=2.)
                   for b in routing.PAIRS for k in plans.methods(cfg) for i in (0, 1)}
        replies["depth", "large", 0]["status"] = "format"
        r = plans.compile_plan(cfg, spec, rows, replies)
        self.assertEqual(r["eligible"], ["small"])
        self.assertEqual(r["winner"], "small")
        self.assertAlmostEqual(r["selection_u"]["small"], .91 + (.03-.001)/4)
        self.assertEqual(live.names(cfg, r), ["x", "small", "large"])
        self.assertEqual(live.names(cfg, dict(winner="large")), ["x", "large"])


class LocalPlan(unittest.TestCase):
    def setUp(self):
        self.models = {k: dict(sha256=k) for k in ("surface", "depth", "joint", "pair")}
        self.gate = dict(sha256="gate", fee=.001)
        r = dict(valid=True, table=["J"]*12, prep=.1)
        self.spec = dict(models=routing.model_ids(self.models), parent="gate", query_fee=.001, winner="m",
                         threshold=2., tables={k: dict(m=r, bad=dict(r, valid=False)) for k in routing.PAIRS})

    def test_reject_modified_tables_even_with_same_parent_id(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "s.json"
            data = routing.seal(self.spec)
            path.write_text(json.dumps(data))
            restored, names = planner.load(path, self.gate, self.models)
            self.assertEqual(restored, data)
            self.assertEqual(set(names), {"plan/depth/m", "plan/surface/m"})
            for changed in (dict(data, threshold=9.), routing.seal(dict(self.spec, parent="wrong"))):
                path.write_text(json.dumps(changed))
                with self.assertRaises(ValueError):
                    planner.load(path, self.gate, self.models)
            broken = deepcopy(self.spec)
            broken["tables"]["depth"]["m"]["table"][0] = "anything"
            path.write_text(json.dumps(routing.seal(broken)))
            with self.assertRaises(ValueError):
                planner.load(path, self.gate, self.models)

    def test_live_lookup_has_no_remote_call_and_only_uses_requested_evidence(self):
        cue = SimpleNamespace(observed=SimpleNamespace(displacement_mm=8.),
                              query=Mock(return_value=(SimpleNamespace(ratio=3.), [dict(ratio=3.)], .2)))
        for mode in "LJT":
            self.spec["tables"]["depth"]["m"]["table"] = [mode]*12
            cue.query.reset_mock()
            with patch.object(planner, "predict", side_effect=[dict(action="reuse", delta=-.1),
                                                              dict(action="inspect")]), \
                    patch.object(remote, "Gateway", side_effect=AssertionError):
                out = planner.route(routing.seal(self.spec), self.models, cue, "depth", "m")
            self.assertEqual(cue.query.call_count, int(mode != "L"))
            self.assertEqual(out["action"], "reuse" if mode == "L" else "inspect")
            self.assertEqual(out["output"]["action"], out["action"])

    def test_lesson_links_are_an_allowlist_with_file_checksums(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "jepa.html").write_bytes(b"lesson")
            (p / "other.html").write_bytes(b"unlisted")
            obj = dict(groups={"jepa": {}, "other": {}},
                       sources={"jepa/index.html": sha256(b"lesson").hexdigest()})
            self.assertEqual(lessons.pages(obj, p / "study.json"), {"jepa.html": b"lesson"})
            (p / "jepa.html").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                lessons.pages(obj, p / "study.json")


if __name__ == "__main__":
    unittest.main()
