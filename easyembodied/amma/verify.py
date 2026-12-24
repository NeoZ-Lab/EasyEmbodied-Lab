"""Recompute the decisions, prices and paired statistics without a simulator or GPU."""
from __future__ import annotations

from math import dist, isclose

from ..config import read_config as read, require
from ..intervention import predict
from ..intervention.model import verify_fit
from ..intervention.study import COST, file_hash
from ..records import digest, local_sources
from ..rua_local import request
from . import advisor, cpu
from .ballot import ballot
from .routing import BUDGETED, PAIRS, POLICIES, decide, fit_gate, model_ids, uncalibrated
from .study import CODES, EXTRA, ORIGIN, SPLITS, check_panel, parents, read_rows, validate


def _window(obs, signals, tick):
    h = obs["history"]
    require(obs["ratio"] is obs["prompt_peak"] is None and len(h) == len(signals) == 19,
            "Observation contains a forecast or an incomplete window")
    a, b = h[0]["cup_surface_m"], h[-1]["cup_surface_m"]
    require(obs["displacement_mm"] == 1000 * dist(a[:2], b[:2]), "Changed displacement")
    for j, (step, item) in enumerate(zip(h, signals), tick-18):
        require(item["tick"] == step["tick"] == j and item["origin"] == j-3
                and item["command"] == j-2 and item["threshold"] > 0 and item["error"] >= 0
                and item["error"] / item["threshold"] == item["ratio"], "Invalid prediction clock or clipping")
    return dict(obs, ratio=max(s["ratio"] for s in signals))


def _cpu(rows, models, gate, policies):
    quota = set()
    for i, row in enumerate(rows):
        if i % 4 == 0:
            quota.clear()
        obs = row["observation"]
        full = _window(obs, row["signals"], row["tick"])
        ds = row["decisions"]
        require(set(ds) == {b + "_" + p for b in PAIRS for p in policies}, "Invalid CPU method set")
        for base, partner in PAIRS.items():
            cheap = predict(models[base], obs)
            heavy = predict(models[partner], full)
            for policy in policies:
                name = base + "_" + policy
                d = ds[name]
                q, gain, reason = decide(gate, base, policy, name not in quota, cheap["delta"],
                                         obs["displacement_mm"])
                if q and policy in BUDGETED:
                    quota.add(name)
                late = d["ms"] > gate["decision_ms"]
                picked = heavy if q and not late else cheap
                require(d["gate_sha256"] == gate.get("sha256") and d["fee"] == gate["fee"]
                        and d["charged"] == q * gate["fee"] and d["gain"] == gain
                        and d["reason"] == ("expired" if q and late else reason)
                        and d["queried"] is q and d["late"] is late and d["cheap"] == cheap
                        and d["output"] == picked and d["action"] == picked["action"]
                        and d["source"] == (partner if q and not late else base)
                        and d["candidate"] == (heavy if q else None)
                        and d["ratio"] == (full["ratio"] if q else None), "CPU decision drift")
                extra = d["additional_ms"]
                require(0 <= d["cheap_ms"] <= d["ms"] and (
                    (q and 0 <= d["query_ms"] <= extra and isclose(d["ms"], d["cheap_ms"] + extra))
                    or (not q and extra is d["query_ms"] is None)), "CPU clock drift")


def _advisor(rows, model, plan, ready, gate, sent):
    from .routing import expected
    lead = plan["rua"]["lead_ticks"]
    for row in rows:
        local = predict(model, row["observation"])
        ds = row["decisions"]
        require(ds["local"] == advisor._decision(local["action"], "local", ds["local"]["ms"], 0., local, None)
                and ds["local"]["ms"] >= 0, "Changed baseline")
        require(set(ds) == ({"local", "always", "blocking", "adaptive"} if gate else
                            {"local", "always", "blocking"}), "Changed advisor methods")
        if gate:
            require(row["adaptive_fork"] == digest([row["start"], row["outcomes"]])
                    and row["early"]["observation"] == row["adaptive"]["observation"],
                    "Mismatched forced and adaptive starts")
        for mode in (["always", "adaptive"] if gate else ["always"]):
            r = row["early" if mode == "always" else mode]
            d = ds[mode]
            obs = r["observation"]
            boundary = r["boundary_ms"]
            tick = 72 - lead
            require(r["tick"] == tick and obs["history"][-1]["tick"] == tick
                    and obs["ratio"] is obs["prompt_peak"] is None
                    and obs["wrist_rgb332"] == row["observation"]["wrist_rgb332"]
                    and obs["wrist_age"] == [v-lead for v in row["observation"]["wrist_age"]]
                    and obs["history"][lead:] == row["observation"]["history"][:-lead]
                    and r["deadline_ms"] == lead * advisor.TICK_MS and len(r["step_ms"]) == lead
                    and all(x >= i*advisor.TICK_MS for i, x in enumerate(r["step_ms"], 1))
                    and boundary >= r["step_ms"][-1] and d["ms"] >= 0
                    and isclose(r["sealed_ms"], boundary + d["ms"]), "Wrong advisor observation or clock")
            forecast = (expected(gate["bins"], obs["displacement_mm"], plan["bin_mm"])
                        if mode == "adaptive" else None)
            query = mode == "always" or forecast > advisor.charge(plan)
            require(query == ("receipt" in r) and r["gain"] == forecast, "Changed advisor admission")
            receipt = None
            if query:
                full = _window(obs, r["signals"], tick)
                q, receipt = r["request"], r["receipt"]
                require(q["id"] not in sent and q == request(q["id"], full, lead_ticks=lead),
                        "Reused ID or changed early evidence")
                sent.add(q["id"])
                require(0 <= r["query_ms"] <= receipt["sent_ms"] <= receipt["received_ms"]
                        and receipt["verdict"] == ballot(q, receipt["response"], ready["model_sha256"])
                        and receipt["verdict"] != "invalid", "Invalid response or reused evidence")
            else:
                require(not r["available"] and "request" not in r and "signals" not in r, "Hidden model call")
            action, reason = advisor.resolve(local["action"], query, receipt if r["available"] else None,
                                             r["deadline_ms"])
            actual = advisor._decision(action, reason, d["ms"], advisor.charge(plan) if query else 0.,
                                       local, forecast)
            require(d == actual and digest(actual) == r["sealed_sha256"], "Late or altered action")
        require(ds["blocking"] == advisor.blocking(row, plan), "Changed diagnostic")


def run(args):
    out, fit = args.out, args.fit
    meta = read(out / "manifest.json")
    kind, plan = meta["kind"], meta["plan"]
    files = {"manifest.json", "calibration.jsonl", "evaluation.jsonl", "gate.json", "summary.json"}
    if kind == "rua":
        files.add("worker.json")
    hashes = read(out / "hashes.json")
    require(hashes == {k: file_hash(out / k) for k in files}, "Study file hash mismatch")
    validate(plan, meta["original"])
    verify_fit(fit.parent)
    models = parents(fit)
    require(meta["parent"] == file_hash(fit / "freeze.json") and meta["models"] == model_ids(models)
            and meta["original"] == read(fit.parent / "manifest.json")["plan"] and meta["utility"] == COST
            and meta["source"] == local_sources(*ORIGIN, *CODES, *EXTRA[kind]), "Mismatched study sources")
    data = {split: read_rows(out / (split + ".jsonl")) for split in SPLITS}
    check_panel(data, meta)
    train, test = (data[s] for s in SPLITS)
    gate = read(out / "gate.json")
    sha = hashes["calibration.jsonl"]
    if kind == "cpu":
        _cpu(train, models, uncalibrated(plan, models), ("always",))
        require(gate == fit_gate(plan, models, train, sha), "Mismatched CPU gate")
        _cpu(test, models, gate, POLICIES)
        summary = cpu.results(test, plan, gate)
    else:
        ready, model, sent = read(out / "worker.json"), models["surface"], set()
        require(ready["worker_sha256"] == meta["source"]["easyembodied/rua_local.py"]
                and ready["prompt_code_sha256"] == meta["source"]["playground/cup_infer.py"],
                "Advisor or prompt source mismatch")
        _advisor(train, model, plan, ready, None, sent)
        require(gate == advisor.train(plan, ready, model, train, sha), "Mismatched advisor gate")
        _advisor(test, model, plan, ready, gate, sent)
        summary = advisor.results(train, test, plan)
    require(read(out / "summary.json") == summary, "Changed statistics")
    print("Verified", kind, len(train), "calibration", len(test), "evaluation",
          len({r["family"] for r in train + test}), "families", gate["sha256"])
