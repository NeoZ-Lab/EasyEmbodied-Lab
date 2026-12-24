"""Fast, deterministic tests for contracts. No checkpoint or GPU required."""
from argparse import Namespace
import contextlib
import io
import socket
import threading
import time
import unittest
from unittest.mock import patch, Mock

import numpy as np

from libero_lab.calibrate import fit
from libero_lab.ablate import blocks, input_view, projection, swapped_donors
from libero_lab.budget import CallBudget, actual_cost
from libero_lab.experiment import models_for
from libero_lab.control import Disturbance, choose_block, sampling_key, tool_options
from inference.client import Client, Models, allocate
from inference.wire import send, receive
from libero_lab.monitor import Monitor, Predictor, pair_score
from libero_lab.policy import Controller
from libero_lab.report import ranking, matched_effect, clustered_tasks, weights
from libero_lab.suite import build_jobs, check_match, grasp_onset
from libero_lab.worker import parse_args, expand_jobs


def obs(t=0):
    rgb = np.full((64, 64, 3), t, dtype=np.uint8)
    return dict(step=t, front=rgb, wrist=rgb, state=[0, 0, 1., 3., 0., 0., .04, -.04],
                action=[0, 0, 0, 0, 0, 0, -1.])


def tensor():
    return np.ones((576, 1408), np.float16)


class TeacherDouble:
    def __init__(self):
        self.pairs = []

    def request(self, arrays):
        self.pairs.append(tuple(int(arrays[k][0, 0, 0]) for k in ("source", "target")))
        return dict(infer_ms=.2, total_ms=.4), {"target": tensor()}


class PolicyDouble:
    def __init__(self):
        self.requests = []

    def request(self, arrays, **kw):
        self.requests.append(kw)
        assert set(arrays) == {"state", "front", "wrist"}
        assert set(kw) == {"timeout", "key", "prompt", "readout"}
        rng = np.random.default_rng(kw["key"])
        return dict(total_ms=.5), dict(actions=rng.uniform(-.3, .3, (10, 7)),
                                       prediction=tensor(), z=rng.normal(size=32), q=rng.normal(size=16))


class ToolDouble:
    def __init__(self, tool="inspect"):
        self.tool = tool
        self.requests = []

    def request(self, arrays, **kw):
        self.requests.append(kw)
        assert set(arrays) == {"front", "wrist"}
        if self.tool == "timeout" or (self.tool == "late-review" and len(self.requests) == 2):
            raise TimeoutError("delayed")
        choices = kw["choices"]
        name = self.tool
        if name in ("conflict","late-review"):
            name = "inspect" if len(self.requests) == 1 else "handback"
        letter = next((v["letter"] for v in choices if v["tool"] == name), choices[-1]["letter"])
        return dict(choice=letter, scores={v["letter"]: float(v["letter"] == letter) for v in choices}), {}


def controller(tool="inspect"):
    models = {"pi05-jepa": PolicyDouble(), "rua": ToolDouble(tool), "teacher": TeacherDouble()}
    args = Namespace(policy="pi05-jepa", monitor="observe", gate="hybrid")
    return Controller(models, args, "pick up the bowl", "trial", 220, None)


def tick(c, t, choice="C"):
    v = obs(t)
    c.advance(v, None)
    return c.dispatch(v, c.candidate(v), choice)


class Contracts(unittest.TestCase):
    def test_paced_credit_and_restart(self):
        budget = CallBudget(10,60,paced=True)
        approved, rows = [],[]
        for i in range(60):
            o = budget.offer("R",45)
            if o["accepted"]:
                approved.append(i+1)
            picked, calls = ("R",2) if o["accepted"] else (None,0)
            rows.append((budget.settle(o,picked,calls),picked,calls))
        self.assertEqual(approved,[1,21,41])
        self.assertEqual(budget.spent,6)
        recovered = CallBudget(10,60,paced=True)
        for index in (1,15):
            with self.assertRaises(ValueError):
                recovered.restore(*rows[index])
            self.assertEqual((recovered.completed,recovered.spent),(0,0))
        for row in rows:
            recovered.restore(*row)
        self.assertEqual(recovered,budget)
        with self.assertRaises(ValueError):
            CallBudget(10,60).restore(*rows[0])
        for rate in (0,1,5,10,20,100,300):
            for size in (1,7,10,60,135):
                b = CallBudget(rate,size,paced=True)
                for i in range(size):
                    action = "R" if i%3 else "S"
                    offer = b.offer(action,50) if i%4 else None
                    pick = action if offer and offer["accepted"] else None
                    b.settle(offer,pick,(1+i%2) if pick=="R" else 0)
                    self.assertLessEqual(b.spent,min(2+i*rate//100,size*rate//100))

    def test_budgeted_gpu_lifetime(self):
        args = parse_args("--policy pi05-jepa --monitor adaptive".split())
        args.allowance = CallBudget(10,10)
        self.assertEqual(models_for(args),["pi05-jepa","teacher"])
        args.allowance = CallBudget(10,60,spent=2,paced=True,completed=1)
        self.assertEqual(args.allowance.unlocked,args.allowance.spent)
        self.assertIn("rua",models_for(args))
        args.allowance.spent,args.allowance.completed = 5,41
        self.assertNotIn("rua",models_for(args))
        manager = Models(["rua"])
        child = manager["rua"] = Mock()
        manager.release_recovery()
        manager.release_recovery()
        child.close.assert_called_once()
        self.assertNotIn("rua",manager)

    def test_order_approval_executes_at_most_one_tool(self):
        c = controller()
        c.confirm_order = True
        _,_,row = tick(c,0,"R")
        a,b = c.models["rua"].requests
        self.assertEqual(row["tool"]["tool"],"inspect")
        self.assertFalse(row["order_conflict"])
        self.assertEqual([v["tool"] for v in a["choices"]], [v["tool"] for v in b["choices"][::-1]])
        self.assertEqual([v["letter"] for v in a["choices"]],[v["letter"] for v in b["choices"]])
        self.assertEqual({k:v for k,v in a.items() if k!="choices"},{k:v for k,v in b.items() if k!="choices"})
        for step in range(1,11):
            row = tick(c,step)[2]
        self.assertTrue(row["handback"])
        self.assertEqual((c.calls,c.rua_steps),(2,10))

    def test_order_conflict_and_second_timeout(self):
        for tool in ("conflict","late-review","handback"):
            c = controller(tool)
            c.confirm_order = True
            _,_,row = tick(c,0,"R")
            self.assertEqual(c.calls,1 if tool=="handback" else 2)
            self.assertEqual(c.rua_steps,0)
            self.assertTrue(row["handback"])
            self.assertEqual(row["fresh_key"],sampling_key("trial",0,4))
            self.assertEqual(row.get("order_conflict",False),tool=="conflict")
            self.assertEqual("rua_error" in row,tool=="late-review")

    def test_abstention_keeps_unbroken_policy_and_forecasts(self):
        for tool in ("conflict","late-review","timeout","handback"):
            with self.subTest(tool=tool):
                c = controller(tool)
                base = controller()
                c.confirm_order = c.keep_on_abstain = True
                for t in range(43):
                    action,stage,row = tick(c,t,"R" if t == 35 else "C")
                    original,phase,expected = tick(base,t)
                    np.testing.assert_array_equal(action,original)
                    self.assertEqual(phase,stage)
                    self.assertEqual(c.monitor.segment,base.monitor.segment)
                    self.assertEqual([q[0] for q in c.monitor.pairs],[q[0] for q in base.monitor.pairs])
                    self.assertEqual(c.samples,base.samples)
                    if t == 35:
                        self.assertTrue(row["kept_candidate"] and row["handback"])
                        self.assertEqual(row["block_hash"],expected["block_hash"])
                        self.assertNotIn("fresh",row)
                        self.assertNotIn("discarded",row)
                self.assertEqual(c.calls,2 if tool in ("conflict","late-review") else 1)
                self.assertEqual(c.rua_steps,0)
                self.assertEqual(c.history,base.history)

    def test_never_use_old_proposal_after_actual_motion(self):
        c = controller()
        c.confirm_order = c.keep_on_abstain = True
        for t in range(16):
            row = tick(c,t,"R" if t==5 else "C")[2]
            if t==5:
                self.assertEqual(row["discarded"],1)
            self.assertNotIn("kept_candidate",row)
        self.assertEqual(c.rua_steps,10)
        self.assertEqual(row["fresh_key"],sampling_key("trial",15,4))
        self.assertEqual(c.monitor.segment,2)

    def test_order_cli(self):
        cmd = "--policy pi05-jepa --monitor adaptive --tag safety --confirm-order --tasks 5 --episodes 30"
        with patch("libero_lab.suite.get_predictor"), patch("libero_lab.suite.prior_runs",return_value={}), \
                contextlib.redirect_stdout(io.StringIO()):
            jobs = build_jobs((cmd+" --pace-budget --budget-per-100 10 --keep-on-abstain").split())
            self.assertTrue(jobs[0].confirm_order and jobs[0].allowance.paced and jobs[0].keep_on_abstain)
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                build_jobs((cmd+" --pace-budget").split())
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            parse_args(["--confirm-order"])
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            parse_args(["--keep-on-abstain"])

    def test_conservative_extra_call_allowance(self):
        budget = CallBudget(rate=10,episodes=60)
        self.assertEqual(budget.capacity,6)
        trace = []
        for choice,n in (("S",0),("R",1),("R",2)):
            accepted = budget.offer(choice,45)
            self.assertTrue(accepted["accepted"])
            trace.append((budget.settle(accepted,choice,n),choice,n))
        self.assertEqual(budget.spent,6)
        denied = budget.offer("R", 50)
        self.assertFalse(denied["accepted"])
        with self.assertRaises(ValueError):
            budget.settle(denied,"R",1)
        trace.append((budget.settle(denied,None,0),None,0))
        clone = CallBudget(rate=10,episodes=60)
        for record, choice, calls in trace:
            clone.restore(record,choice,calls)
        self.assertEqual(clone.spent,budget.capacity)
        self.assertFalse(CallBudget(10,10).offer("R", 50)["accepted"])
        with self.assertRaises(ValueError):
            actual_cost("S",1)

    def test_feature_ablations_keep_targets_and_time(self):
        rng = np.random.default_rng(42)
        def sequence(seed, condition):
            return dict(info=dict(task="t5", seed=seed, id=str(seed)+condition, fault=dict(
                        kind=condition,start=10,length=8,magnitude=.8)),
                        t=np.arange(0,50,5), z=rng.normal(size=(10,9)), q=rng.normal(size=(10,7)),
                        state=rng.normal(size=(10,8)), actions=rng.normal(size=(10,10,7)))
        train = [sequence(i,"none") for i in range(4)]
        a,b,c = sequence(10,"shift"),sequence(11,"shift"),sequence(12,"none")
        projections = {v:projection(train,v,4) for v in ("z","q","zq")}
        donors = swapped_donors([a,b,c])
        self.assertIs(donors["10shift"], b)
        self.assertNotIn("12none", donors)
        x, y = blocks(a, projections, "z")
        self.assertEqual(input_view(a,"zq").shape, (10,16))
        for view,donor in (("q",None),("zq",None),("zq",b)):
            alt, target = blocks(a,projections,view,donor)
            np.testing.assert_array_equal(target,y)
            np.testing.assert_array_equal(alt[:,-35:],x[:,-35:])
            self.assertFalse(np.allclose(alt,x))
        a["z"][5:, :] += 8
        later, _ = blocks(a,projections,"z")
        np.testing.assert_array_equal(later[:5],x[:5])

    def test_multitask_sweep(self):
        cmd = "--tasks 0,2,5 --seed 30 --episodes 2 --tag test --policy pi05-jepa --monitor adaptive "
        cmd += "--with-control --conditions none,shift,slip --at-grasp"
        with patch("libero_lab.suite.get_predictor"), patch("libero_lab.suite.prior_runs",return_value={}), \
                patch("libero_lab.suite.grasp_onset",side_effect=[35, 50, 40]), contextlib.redirect_stdout(io.StringIO()):
            jobs = build_jobs(cmd.split())
        self.assertEqual(len(jobs), 36)
        self.assertEqual({(j.task,j.fault_at) for j in jobs}, {(0,35),(2,50),(5,40)})
        self.assertEqual([(v.monitor,v.tag) for v in jobs[:2]], [("observe","test-control"),("adaptive","test")])
        with self.assertRaises(ValueError):
            check_match(jobs[0], {"id":"unrelated"}, None)
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            build_jobs((cmd+" --fault-at 10").split())

    def test_scheduled_from_training_pool(self):
        model = Mock(meta={"task":"t5","train":["a","b"],"validation":["c"]})
        def clean(t):
            return (dict(success=True,task="t5",fault={"kind":"none"},intervention=None),
                    [{}]+[dict(command=[0]*6+[1 if i>=t else -1]) for i in range(80)])
        with patch("libero_lab.suite.read_episode", side_effect=[clean(31),clean(34),clean(38)]):
            self.assertEqual(grasp_onset(model), 40)

    def test_pair_diff_resamples_whole_initial_states(self):
        # Two opposite changes cancel on every seed. Treating the rows as
        # independent draws would produce a nonzero interval.
        pairs = [dict(task="t5", seed=s, baseline=b, adaptive=1-b)
                 for s in range(6) for b in (0, 1)]
        score = matched_effect(pairs)
        self.assertEqual(score["initial_states"], 6)
        self.assertEqual(score["bootstrap95_pp"], [0., 0.])
        self.assertEqual((score["rescued"], score["harmed"]), (6, 6))

    def test_rankings_include_ties(self):
        self.assertEqual(ranking([2, 3], [0, 1])["auroc"], 1.)
        self.assertEqual(ranking([0, 1], [2, 3])["auroc"], 0.)
        self.assertEqual(ranking([1, 1], [1, 1])["ap"], .5)
        self.assertEqual(ranking([1, 1], [1, 1])["auroc"], .5)

    def test_task_clusters_and_zero_denominator(self):
        one = [dict(task="a", seed=s, baseline=0, adaptive=1) for s in (1,2)]
        others = [dict(task=t, seed=1, baseline=1, adaptive=0) for t in "bcde"]
        self.assertIsNone(matched_effect(one)["harm_rate"])
        self.assertIsNone(matched_effect(others)["rescue_rate"])
        result = clustered_tasks(one+others)
        self.assertEqual(result["tasks"], 5)
        self.assertEqual(result["change_pp"], -60)
        self.assertEqual(result["by_task"][0]["without_pp"], -100)
        self.assertEqual(result["by_task"][1]["without_pp"], -50)
        self.assertLess(result["bootstrap95_pp"][0], result["bootstrap95_pp"][1])

    def test_matched_weights(self):
        def meta(revision, gpu):
            return dict(policy="pi", models={"pi":dict(revision=revision,gpu=gpu),"rua":dict(gpu=gpu)})
        self.assertEqual(weights(meta("1",0)), weights(meta("1",1)))
        self.assertNotEqual(weights(meta("1",0)), weights(meta("2",0)))

    def test_socket_roundtrip(self):
        with contextlib.ExitStack() as stack:
            a, b = [stack.enter_context(s) for s in socket.socketpair()]
            value = tensor()
            thread = threading.Thread(target=send, args=(a, {"prompt": "机器人"}, {"z": value}))
            thread.start()
            meta, arrays = receive(b)
            thread.join()
            self.assertEqual(meta, {"prompt": "机器人"})
            np.testing.assert_array_equal(arrays["z"], value)
            with self.assertRaises(ValueError):
                send(a, {}, {"unsafe": np.array([{}], dtype=object)})

    def test_gpu_reservations(self):
        cards = [dict(index=0, free=38000, busy=80), dict(index=1, free=28000, busy=10)]
        slots = allocate(["pi05", "teacher", "rua"], cards=cards, profile="default")
        self.assertNotEqual(slots["pi05"]["index"], slots["rua"]["index"])
        self.assertEqual(allocate(["teacher"], "1", cards)["teacher"]["index"], 1)
        with self.assertRaises(RuntimeError):
            allocate(["pi05", "rua"], "1", cards, profile="default")
        self.assertEqual(allocate([], cards=[]), {})

    def test_fragmented_shared_cards(self):
        names = ["pi05-jepa", "teacher", "rua"]
        cards = [dict(index=1, free=23552, busy=0), dict(index=7, free=18800, busy=0)]
        plan = allocate(names, cards=cards, profile="default")
        self.assertEqual([plan[m]["index"] for m in names], [1, 1, 7])
        self.assertEqual([c["free"] for c in cards], [23552, 18800])
        with self.assertRaises(RuntimeError):
            allocate(names, "1", cards, profile="default")

    def test_batch_one_memory_boundaries(self):
        names = ["pi05-jepa", "teacher", "rua"]
        cards = [dict(index=2, free=24960, busy=100), dict(index=5, free=7296, busy=0)]
        plan = allocate(names, cards=cards, profile="a800-batch1")
        self.assertEqual([plan[m]["index"] for m in names], [2, 5, 2])
        self.assertEqual([plan[m]["limit"] for m in names], [8192, 2432, 10752])
        for index in range(2):
            reduced = [dict(c, free=c["free"] - int(i == index)) for i,c in enumerate(cards)]
            with self.assertRaises(RuntimeError):
                allocate(names, cards=reduced, profile="a800-batch1")
        with self.assertRaises(ValueError):
            allocate(names, cards=cards, profile="typo")

    def test_streaming_spares_memory_without_changing_headroom(self):
        names = ["pi05-jepa", "teacher", "rua"]
        cards = [dict(index=1, free=16768, busy=45), dict(index=5, free=7296, busy=0)]
        with self.assertRaises(RuntimeError):
            allocate(names, cards=cards, profile="a800-batch1")
        plan = allocate(names, cards=cards, profile="a800-stream")
        self.assertEqual(plan["pi05-jepa"]["index"], 1)
        self.assertEqual(plan["rua"]["limit"], 2432)
        self.assertNotEqual(plan["rua"]["index"],plan["teacher"]["index"])
        cards[1]["free"] -= 1
        with self.assertRaises(RuntimeError):
            allocate(names, cards=cards, profile="a800-stream")

    def test_restart_failed_tool_between_episodes(self):
        models = Models(["rua"], "1")
        stale = models["rua"] = Mock()
        stale.sock.fileno.return_value = -1
        with patch("inference.client.allocate", return_value={"rua": {"index": 1}}) as plan, \
                patch("inference.client.Client") as new:
            models.ensure_recovery()
            stale.reap.assert_called_once()
            new.return_value.sock.fileno.return_value = 3
            models.ensure_recovery()
            plan.assert_called_once_with(["rua"], "1")
            self.assertIs(models["rua"], new.return_value)
            new.return_value.ready.assert_called_once()
            models.stack.close()
            new.return_value.close.assert_called_once()

    def test_timeout_detaches_before_reaping(self):
        # No request result can be read from the delayed process, and its
        # potentially slow CUDA teardown must not delay the current handback.
        client = object.__new__(Client)
        client.name, client.calls, client.sock = "rua", 0, Mock()
        client.sock.fileno.return_value = 4
        client.proc = Mock()
        client.proc.poll.return_value = None
        with patch("inference.client.receive", side_effect=TimeoutError("delayed")):
            with self.assertRaises(TimeoutError):
                client.request({},timeout=.1)
        client.proc.terminate.assert_called_once()
        client.sock.close.assert_called_once()
        client.proc.wait.assert_not_called()
        client.reap()
        client.proc.wait.assert_called_once()

    def test_expired_transfer_deadline(self):
        with contextlib.ExitStack() as stack:
            a, b = [stack.enter_context(s) for s in socket.socketpair()]
            with self.assertRaises(TimeoutError):
                send(a, {}, deadline=time.monotonic()-1)
            send(a, {"ok": True}, deadline=time.monotonic()+1)
            with self.assertRaises(TimeoutError):
                receive(b, deadline=time.monotonic()-1)
            msg, _ = receive(b, deadline=time.monotonic()+1)
            self.assertTrue(msg["ok"])

    def test_cli(self):
        with contextlib.redirect_stderr(io.StringIO()):
            for line in ("--monitor observe", "--gpu 1;exit", "--fork-at 42", "--tag ../tmp",
                         "--fork-at 5 --branches C,S", "--calibration /tmp/unsafe",
                         "--policy pi05 --monitor adaptive", "--magnitude nan", "--fork-on-alarm"):
                with self.assertRaises(SystemExit, msg=line):
                    parse_args(line.split())
        self.assertEqual(parse_args(["--fork-at", "40"]).branches, ["C", "A"])
        self.assertFalse(parse_args([]).advanced)

    def test_plant_and_camera(self):
        command = np.zeros(7)
        command[-1] = 1
        sensor = Disturbance("occlude", 3, 2, .7)
        v = obs(3)
        changed, label = sensor.sense(v)
        self.assertEqual(label, "occlude")
        self.assertNotEqual(v["front"][30, 30, 0], changed["front"][30, 30, 0])
        self.assertIs(v["wrist"], changed["wrist"])
        for kind in ("shift", "slip", "stall"):
            plant = Disturbance(kind, 3, 2, .8)
            command[1] = .7
            self.assertEqual([plant.actuate(t, command)[1] for t in range(2, 6)], [None, kind, kind, None])
            a, _ = plant.actuate(3, command)
            self.assertFalse(np.allclose(a, command))
            self.assertEqual(command[1], .7)
            self.assertLessEqual(np.max(np.abs(a)), 1.)

    def test_control_pairs(self):
        job = parse_args("--policy pi05-jepa --monitor adaptive --with-control --tag paired "
                         "--seed 20 --episodes 2 --conditions none,shift,decoy".split())
        jobs = expand_jobs(job)
        self.assertEqual(len(jobs), 12)
        for a,b in zip(jobs[::2], jobs[1::2]):
            self.assertEqual((a.seed,a.fault,a.noise), (b.seed,b.fault,b.noise))
            self.assertEqual((a.tag,a.monitor,b.monitor), ("paired-control","observe","adaptive"))
        d = Disturbance("decoy", 20, 5, .8)
        with self.assertRaises(ValueError):
            d.actuate(20, np.zeros(7))
        a, label = d.actuate(20, np.zeros(7), np.ones(7))
        self.assertEqual(label, "decoy")
        np.testing.assert_array_equal(a, np.ones(7))

    def test_common_noise(self):
        base = sampling_key("abc", 40)
        keys = {sampling_key("abc", t, i) for t in (35, 40) for i in range(5)}
        self.assertEqual(len(keys), 10)
        self.assertIn(base, keys)
        self.assertEqual(sampling_key("abc", 40), base)

    def test_resample(self):
        plans = [np.full((10, 7), i/4.) for i in range(4)]
        self.assertEqual(choose_block(plans, plans[2])[0], 2)
        self.assertEqual(choose_block(plans, None)[0], 0)
        self.assertEqual(choose_block([plans[0]]*4, plans[0])[0], 0)
        plans[0][1, 1] = float("nan")
        with self.assertRaises(ValueError):
            choose_block(plans, None)

    def test_pair_clock(self):
        c = controller()
        for t in range(42):
            _, _, info = tick(c, t)
            self.assertLessEqual(len(c.monitor.pairs), 7)
            if t % 5 == 0:
                self.assertEqual("e31" in info["signals"], t >= 35)
                if t >= 35:
                    self.assertEqual(info["signals"]["due"], t-4)
        self.assertEqual(c.models["teacher"].pairs, [(0, 31), (5, 36), (10, 41)])
        self.assertLess(pair_score(tensor(), tensor())["e31"], 1e-5)
        self.assertAlmostEqual(pair_score(tensor(), -tensor())["e31"], 2, places=4)
        with self.assertRaises(ValueError):
            c.monitor.advance(43, obs(43)["front"], c.models["teacher"])

    def test_same_point(self):
        c = controller()
        for t in range(15):
            tick(c, t)
        v = obs(15)
        c.advance(v, None)
        base = c.candidate(v)
        other = c.clone()
        action, _, a = c.dispatch(v, base)
        np.testing.assert_array_equal(action, base.actions[0])
        _, _, b = other.dispatch(v, base, "S")
        self.assertEqual(a["block_hash"], b["proposal_hash"])
        self.assertEqual(b["resample"]["hashes"][0], a["block_hash"])
        self.assertEqual(b["discarded"], 3)
        self.assertEqual(other.samples, c.samples+3)
        self.assertEqual(len(other.monitor.pairs), 1)
        self.assertEqual(len(c.monitor.pairs), 4)
        for t in range(16, 20):
            tick(c, t)
            tick(other, t)
        self.assertEqual(tick(c, 20)[2]["key"], tick(other, 20)[2]["key"])

    def test_takeover_handback(self):
        c = controller()
        for t in range(15):
            tick(c, t)
        _, _, first = tick(c, 15, "R")
        self.assertEqual(first["controller"], "rua")
        self.assertEqual(first["tool"]["tool"], "inspect")
        self.assertEqual(len(c.queue), 0)
        self.assertEqual(len(c.monitor.pairs), 0)
        for t in range(16, 25):
            self.assertEqual(tick(c, t)[2]["controller"], "rua")
        _, _, info = tick(c, 25)
        self.assertTrue(info["handback"])
        self.assertEqual(c.rua_steps, 10)
        self.assertEqual(c.calls, 2)
        self.assertEqual(c.monitor.segment, 2)
        self.assertEqual(info["key"], sampling_key("trial", 25, 4))
        for t in range(26, 57):
            tick(c, t)
        self.assertEqual(c.models["teacher"].pairs, [(25, 56)])
        for call in c.models["rua"].requests:
            self.assertTrue({"fault", "seed", "applied", "success", "objects"}.isdisjoint(call))
            self.assertLessEqual(len(call["history"]), 3)

    def test_timeout_consumes_attempt(self):
        c = controller("timeout")
        with contextlib.redirect_stdout(io.StringIO()):
            _, _, info = tick(c, 0, "R")
        self.assertTrue(info["handback"])
        self.assertEqual(info["rua_error"], "TimeoutError")
        self.assertEqual(c.calls, 1)
        self.assertEqual(c.samples, 2)
        self.assertNotEqual(info["fresh_key"], info["key"])
        self.assertEqual(c.rua_steps, 0)
        self.assertEqual(len(c.queue), 4)
        for t in range(1, 5):
            tick(c, t)
        with self.assertRaises(RuntimeError):
            tick(c, 5, "R")

    def test_tools_bounded(self):
        choices = tool_options(obs()["state"], -1., [10, 0, 0], 10)
        self.assertTrue(all(v["steps"] <= 10 for v in choices))
        self.assertEqual(choices[-1]["tool"], "handback")
        with self.assertRaises(ValueError):
            tool_options(obs()["state"], 1., [np.nan]*3, 20)

    def test_preserve_thin_bowl_edge(self):
        # In the first development fork an 11 mm grip was holding the bowl.
        for span in (.004, .011, .040, .079):
            state = obs()["state"][:6] + [span/2, -span/2]
            options = tool_options(state, 1., [0, .06, 0], 40)
            self.assertTrue(all(v["grip"] == 1. for v in options))
            self.assertEqual(any(v["tool"] == "close" for v in options), span > .030)
        state = obs()["state"][:6] + [.001, -.001]
        self.assertIn("retry_grasp", {v["tool"] for v in tool_options(state, 1., [0]*3, 40)})

    def test_loss_while_closing(self):
        before = obs()["state"][:6] + [.005, -.005]
        now = before[:6] + [.015, -.015]
        now[2] += .015
        hist = [dict(state=before, command=np.ones((5, 7)))]
        opts = tool_options(now, 1., [0,.012,0], 40, history=hist)
        self.assertEqual({t["tool"] for t in opts}, {"regrip", "close", "handback"})
        self.assertEqual(opts[0]["target"], before[:3])
        self.assertTrue(all(t["grip"] == 1 for t in opts))
        hist[0]["command"][0, -1] = -1
        self.assertNotIn("regrip", {t["tool"] for t in tool_options(now, 1., [0]*3, 40, history=hist)})

    def test_frozen_calibration(self):
        rng = np.random.default_rng(8)
        runs = [dict(z=rng.normal(size=(12, 32)), q=rng.normal(size=(12, 16)),
                     actions=rng.normal(size=(12, 10, 7)), state=rng.normal(size=(12, 8)),
                     long=[dict(issued=t, due=t+31, e31=.10, p90=.2) for t in range(0, 30, 5)])
                for _ in range(6)]
        arrays, metrics = fit(runs[:4], runs[4:], rank=6)
        runs[-1]["z"] += 15
        variant, _ = fit(runs[:4], runs[4:], rank=6)
        np.testing.assert_array_equal(arrays["weights"], variant["weights"])
        model = Predictor(arrays)
        model.meta = metrics
        m = Monitor(model)
        m.advance(0, obs(0)["front"], None)
        r = runs[0]
        s, _ = m.observe(r["z"][0], r["q"][0], r["state"][0], None)
        self.assertNotIn("e5", s)
        m.issue(obs(0)["front"], tensor(), r["state"][0], r["actions"][0])
        for t in range(1, 6):
            m.advance(t, obs(t)["front"], None)
        s, _ = m.observe(r["z"][1], r["q"][1], r["state"][1], None)
        self.assertEqual(s["source5"], 0)
        self.assertEqual(s["due5"], 5)
        self.assertEqual(m.recommend(dict(e31=.35))[0], "R")
        self.assertEqual(Monitor(model, "motion").recommend(dict(e31=.35))[0], "C")
        self.assertEqual(Monitor(model, "jepa").recommend(dict(e31=.12))[0], "S")


if __name__ == "__main__":
    unittest.main()
