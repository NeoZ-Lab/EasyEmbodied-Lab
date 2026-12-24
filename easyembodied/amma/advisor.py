"""One early, optional Fast-RUA consultation. The GPU never owns the control loop."""
from __future__ import annotations

from collections import Counter
from dataclasses import asdict
from secrets import token_hex
from time import perf_counter_ns, sleep

from ..config import require
from ..intervention import predict
from ..intervention.evaluation import timings
from ..intervention.study import write
from ..panda import ACTIONS
from ..records import digest
from ..rua_local import request
from .ballot import worker
from .opportunity import fork
from .routing import bins, expected, seal
from .study import cases, check_panel, configure, finalize, parents, register, report, store

TICK_MS = 40


def charge(plan):
    # One residual window and one two-order consultation. Time already in the
    # simulated movement cannot be charged again as elapsed task time.
    return plan["call_price"] + plan["rua"]["call_price"]


def train(plan, ready, model, rows, sha):
    gains = []
    for row in rows:
        ds, out = row["decisions"], row["outcomes"]
        gain = out[ds["always"]["action"]]["utility"] - out[ds["local"]["action"]]["utility"]
        gains.append((row["early"]["observation"]["displacement_mm"], gain))
    return seal(dict(schema=1, advisor=ready["model_sha256"], model=model["sha256"], calibration=sha,
                     plan_sha256=digest(plan), fee=charge(plan),
                     bins=bins(gains, plan["bin_mm"], plan["prior"])))


def resolve(local, queried, receipt, budget):
    """A missing, expired, invalid or disputed reply cannot replace the local choice."""
    if not queried:
        return local, "save"
    if receipt is None or receipt["received_ms"] > budget:
        return local, "expired"
    vote = receipt["verdict"]
    if vote in ACTIONS:
        return vote, "agreed"
    return local, vote


def _decision(action, reason, ms, fee, output, forecast):
    return dict(action=action, reason=reason, source="rua" if reason == "agreed" else "surface",
                queried=fee > 0, late=reason == "expired", charged=fee, ms=ms,
                gain=forecast, cheap=output)


def trial(seed, force, model, plan, gate, mode, submit):
    """Tick the approach at 25 Hz. Ignore late replies until after the physical fork."""
    lead = plan["rua"]["lead_ticks"]
    budget = lead * TICK_MS
    tick = 72 - lead
    pending = None
    start = None
    record = {}
    gain = None
    local_ms = 0.0

    def early(cue):
        nonlocal start, pending, gain
        start = perf_counter_ns()
        obs = cue.observed
        require(obs.history[-1].tick == tick and obs.ratio is None, "Bad advisor prefix")
        if gate is not None:
            gain = expected(gate["bins"], obs.displacement_mm, plan["bin_mm"])
        if mode == "always" or gain > charge(plan):
            augmented, trace, query_ms = cue.query()
            req = request(token_hex(16), augmented, lead_ticks=lead)
            pending = submit(req, start)
            record.update(request=req, signals=trace, query_ms=query_ms)
        record.update(tick=tick, observation=asdict(obs), deadline_ms=budget, gain=gain, step_ms=[])

    def pace(frame):
        due = start + (frame - tick) * TICK_MS * 1_000_000
        delay = due - perf_counter_ns()
        if delay > 0:
            sleep(delay / 1e9)
        record["step_ms"].append((perf_counter_ns()-start) / 1e6)

    def commit(cue):
        nonlocal local_ms
        available = perf_counter_ns()
        # Take a non-blocking snapshot, once. No advisor future is read after
        # this point until the two simulator branches have both finished.
        receipt = pending.result() if pending is not None and pending.done() else None
        output = predict(model, cue.observed)
        local_ms = (perf_counter_ns()-available) / 1e6
        action, reason = resolve(output["action"], pending is not None, receipt, budget)
        sealed = perf_counter_ns()
        decision = _decision(action, reason, (sealed-available)/1e6,
                             charge(plan) if pending is not None else 0., output, gain)
        record.update(boundary_ms=(available-start)/1e6, sealed_ms=(sealed-start)/1e6,
                      available=receipt is not None, sealed_sha256=digest(decision))
        return {"local": _decision(output["action"], "local", local_ms, 0., output, None),
                mode: decision}

    row = fork(seed, force, commit, early=early, lead_ticks=lead, pace=pace)
    receipt = pending.result(timeout=125) if pending is not None else None
    require(digest(row["decisions"][mode]) == record["sealed_sha256"], "Changed after commitment")
    if receipt:
        record["receipt"] = receipt
    row["early"] = record
    return row


def blocking(row, plan):
    """Secondary diagnostic only. Never modifies the real-time decision or its timing."""
    rec = row["early"]
    reply = rec["receipt"]
    local = row["decisions"]["local"]
    action, reason = resolve(local["action"], True, reply, float("inf"))
    wait = max(0., reply["received_ms"] - rec["deadline_ms"])
    return _decision(action, reason, wait + local["ms"],
                     charge(plan) + wait * plan["second_price"] / 1000, local["cheap"], None)


def _measure(split, model, plan, gate, submit):
    for seed, force in cases(plan, split, "rua"):
        if gate is not None:
            first = trial(seed, force, model, plan, gate, "adaptive", submit)
        ref = trial(seed, force, model, plan, None, "always", submit)
        if gate is not None:
            require(all(first[k] == ref[k] for k in ("start", "family", "outcomes", "tape_sha256",
                                                     "observation_sha256", "label"))
                    and first["early"]["observation"] == ref["early"]["observation"]
                    and first["decisions"]["local"]["cheap"] == ref["decisions"]["local"]["cheap"],
                    "Advisor comparison did not match")
            ref["adaptive"] = first["early"]
            ref["adaptive_fork"] = digest([first["start"], first["outcomes"]])
            ref["decisions"]["adaptive"] = first["decisions"]["adaptive"]
        ref["decisions"]["blocking"] = blocking(ref, plan)
        yield [ref]


def diagnostics(records):
    replies = [r["receipt"] for r in records if "receipt" in r]
    out = dict(n=len(records), calls=len(replies), unique_inputs=len({
        r["response"].get("digest") for r in replies}), boundary=timings([r["boundary_ms"] for r in records]),
        sealed=timings([r["sealed_ms"] for r in records]), votes=dict(Counter(r["verdict"] for r in replies)))
    if replies:
        out.update(timely=sum("receipt" in r and r["available"] and
                             r["receipt"]["received_ms"] <= r["deadline_ms"] for r in records),
                   wall=timings([r["received_ms"] for r in replies]),
                   inference=timings([r["response"]["ms"] for r in replies]),
                   peak_mib=max(r["response"]["peak_mib"] for r in replies),
                   peak_reserved_mib=max(r["response"]["peak_reserved_mib"] for r in replies))
    return out


def results(train_rows, rows, plan):
    out = report(rows, ("local", "always", "adaptive", "blocking"),
                 (("always", "local"), ("adaptive", "local"), ("adaptive", "always"),
                  ("blocking", "local")), plan["bootstrap"])
    out["requests"] = dict(calibration=diagnostics([r["early"] for r in train_rows]),
                           always=diagnostics([r["early"] for r in rows]),
                           adaptive=diagnostics([r["adaptive"] for r in rows]))
    return out


def run(args):
    out = args.out
    model = parents(args.fit)["surface"]
    configure()
    with worker(args.python, args.model) as (ready, submit):
        meta = register(out, args.fit, args.config, 1, "rua")
        write(out / "worker.json", ready)
        print("Advisor ready", ready["device"], ready["peak_mib"], "MiB", flush=True)
        plan = meta["plan"]
        rows, sha = store(out, "calibration", _measure("calibration", model, plan, None, submit))
        check_panel(dict(calibration=rows), meta)
        gate = train(plan, ready, model, rows, sha)
        write(out / "gate.json", gate)
        test, _ = store(out, "evaluation", _measure("evaluation", model, plan, gate, submit))
    check_panel(dict(calibration=rows, evaluation=test), meta)
    summary = results(rows, test, plan)
    finalize(out, summary, ("worker.json",))
    print(summary["requests"])
