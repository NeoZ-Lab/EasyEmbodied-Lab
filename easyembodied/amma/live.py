"""Eight fresh, deadline-limited, single-order planner trials. Author ZZH."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from random import Random
from time import perf_counter_ns, sleep

from ..config import read_config as read, require
from ..intervention import predict, utility
from ..intervention.evaluation import timings
from ..intervention.study import file_hash, label, write
from ..records import digest, local_sources
from . import remote
from .opportunity import fork
from .study import configure, parents, read_rows, report, store

BUDGET = 480
FILE = "easyembodied/amma/live.py"


def prompt(obs, peak):
    return ("One simulated robot has two choices for a grasp. Option 0 reuses the last target estimate. "
            "Option 1 takes a second measurement which costs 0.025 utility. A failed grasp costs about 1. "
            "The arm descends in 12 control ticks. No new image arrives beforehand. "
            f"The visible cup surface moved {obs['displacement_mm']:.3f} mm over the measured window. "
            f"The two wrist captures are {obs['wrist_age'][0]} and {obs['wrist_age'][1]} ticks old. "
            f"Peak prediction error divided by its threshold is {peak:.4f}. Larger values indicate surprise. "
            "Choose one action. Return only [0] or [1].")


def names(cfg, spec):
    # One call per distinct alias. The validation winner may be the first listed Qwen.
    return list(dict.fromkeys((cfg["baseline"], spec["winner"], cfg["candidates"][0])))


def grid(cfg):
    cases = [(s, f) for s in range(*cfg["live"]) for f in cfg["live_forces_n"]]
    Random(cfg["shuffle_seed"]).shuffle(cases)
    return cases


def decide(local, receipt, fee, elapsed, blocking=False):
    late = receipt is None or receipt["received_ms"] > BUDGET
    ok = receipt is not None and receipt["reply"]["status"] == "ok"
    used = ok and (blocking or not late)
    reason = "expired" if late and not blocking else "accepted" if used else "invalid"
    return dict(action=receipt["reply"]["choices"][0] if used else local["action"],
                source="planner" if used else "surface", queried=True, late=late, reason=reason,
                ms=elapsed, charged=fee + (.004*elapsed/1000 if blocking else 0.))


def _local(local, ms):
    return dict(action=local["action"], source="surface", output=local, ms=ms, queried=False,
                late=False, charged=0., reason="local")


def _exchange(client, cfg, model, text, version, start):
    issued = (perf_counter_ns()-start)/1e6
    reply = remote.ask(client, cfg, model, text, 1, ["reuse", "inspect"], revision=version)
    return dict(issued_ms=issued, received_ms=(perf_counter_ns()-start)/1e6, reply=reply)


def simulate(cfg, spec, local, versions):
    endpoints = names(cfg, spec)
    clients = {k: remote.Gateway(cfg["timeout_s"]) for k in endpoints}
    charge = cfg["api_call_price"]+.001
    with ThreadPoolExecutor(max_workers=len(endpoints)) as pool:
        for i, (seed, force) in enumerate(grid(cfg)):
            evidence, jobs = {}, {}

            def offer(cue):
                start = perf_counter_ns()
                evidence["start"] = start
                obs, rows, ms = cue.query()
                early = asdict(cue.observed)
                text = prompt(early, obs.ratio)
                for name in endpoints[i % len(endpoints):] + endpoints[:i % len(endpoints)]:
                    jobs[name] = pool.submit(_exchange, clients[name], cfg, name, text, versions[name], start)
                evidence.update(observation=early, trace=rows, query_ms=ms, prompt=digest(text), tick_ms=[])

            def pace(frame):
                due = evidence["start"] + (frame-60)*40_000_000
                wait = (due-perf_counter_ns())/1e9
                if wait > 0:
                    sleep(wait)
                evidence["tick_ms"].append((perf_counter_ns()-evidence["start"])/1e6)

            def commit(cue):
                boundary = perf_counter_ns()
                present = {n: job.result() for n, job in jobs.items() if job.done()}
                cheap = predict(local, cue.observed)
                ms = (perf_counter_ns()-boundary)/1e6
                actions = {"local": _local(cheap, ms)}
                for name in endpoints:
                    actions[name] = decide(cheap, present.get(name), charge, ms)
                evidence.update(available=list(present), boundary_ms=(boundary-evidence["start"])/1e6,
                                sealed_ms=(perf_counter_ns()-evidence["start"])/1e6, sealed=digest(actions))
                return actions

            row = fork(seed, force, commit, early=offer, pace=pace)
            del evidence["start"]
            receipts = {n: job.result() for n, job in jobs.items()}
            actions = row["decisions"]
            require(digest(actions) == evidence["sealed"], "Changed a committed decision")
            for name, receipt in receipts.items():
                delay = max(0., receipt["received_ms"]-BUDGET)
                actions[name+"/wait"] = decide(actions["local"]["output"], receipt, charge, delay, True)
            row.update(early=evidence, receipts=receipts)
            print("Live case", i+1, [(k, v["reply"]["status"], round(v["received_ms"]))
                                   for k, v in receipts.items()], flush=True)
            yield [row]


def summarize(rows, cfg, spec):
    endpoints = names(cfg, spec)
    methods = [k for n in endpoints for k in (n, n + "/wait")]
    summary = report(rows, ["local", *methods], [(k, "local") for k in methods], cfg["bootstrap"])
    summary["response"] = {}
    for name in endpoints:
        calls = [r["receipts"][name] for r in rows]
        summary["response"][name] = dict(
            timing=timings([c["received_ms"] for c in calls]),
            valid=sum(c["reply"]["status"] == "ok" for c in calls),
            tokens=sum(c["reply"].get("tokens", {}).get("total_tokens", 0) for c in calls),
            accepted=sum(r["decisions"][name]["source"] == "planner" for r in rows))
    return summary


def run(args, cfg, spec):
    probes = read(args.out / "probe.json")["responses"]
    versions = {k: probes[k]["version"] for k in names(cfg, spec)}
    configure()
    local = parents(args.fit)["surface"]
    out = args.out / "live"
    out.mkdir(exist_ok=False)
    write(out / "manifest.json", dict(source=local_sources(FILE), frozen=spec["sha256"],
                                      versions=versions, deadline_ms=BUDGET, author="ZZH"))
    rows, sha = store(out, "evaluation", simulate(cfg, spec, local, versions))
    summary = summarize(rows, cfg, spec)
    write(out / "summary.json", summary)
    write(out / "hashes.json", dict(evaluation=sha, summary=file_hash(out / "summary.json")))
    print(summary["response"])


def verify(args, cfg, spec):
    from .verify import _window

    out = args.out / "live"
    meta = read(out / "manifest.json")
    hashes = read(out / "hashes.json")
    require(meta["source"] == local_sources(FILE) and meta["frozen"] == spec["sha256"]
            and meta["deadline_ms"] == BUDGET and hashes["evaluation"] == file_hash(out / "evaluation.jsonl")
            and hashes["summary"] == file_hash(out / "summary.json"), "Changed live study")
    rows = read_rows(out / "evaluation.jsonl")
    model = parents(args.fit)["surface"]
    fee = cfg["api_call_price"]+.001
    for r, pair in zip(rows, grid(cfg), strict=True):
        e, ds = r["early"], r["decisions"]
        local = predict(model, r["observation"])
        inputs = _window(e["observation"], e["trace"], 60)
        require((r["reset_seed"], r["force_n"]) == pair and r["tick"] == 72
                and digest(prompt(inputs, inputs["ratio"])) == e["prompt"]
                and len(e["tick_ms"]) == 12 and all(t >= 40*i for i, t in enumerate(e["tick_ms"], 1))
                and e["observation"]["history"][12:] == r["observation"]["history"][:-12]
                and e["sealed_ms"] >= e["boundary_ms"] >= BUDGET
                and r["label"] == label(r["outcomes"]) and all(
                    v["start"] == r["start"] and v["utility"] == utility(v, k) for k,v in r["outcomes"].items()),
                "Live clock or case mismatch")
        actions = {"local": _local(local, ds["local"]["ms"])}
        for name in names(cfg, spec):
            receipt = r["receipts"][name]
            reply = receipt["reply"]
            require(reply["model"] == name and (reply["status"] != "ok" or
                    (reply["version"] == meta["versions"][name] and reply["choices"] in (["reuse"], ["inspect"])))
                    and e["query_ms"] <= receipt["issued_ms"] <= receipt["received_ms"], "Wrong reply")
            actual = receipt if name in e["available"] else None
            actions[name] = decide(local, actual, fee, ds["local"]["ms"])
            wait = max(0., receipt["received_ms"] - BUDGET)
            require(ds[name+"/wait"] == decide(local, receipt, fee, wait, True), "Wrong delayed diagnostic")
        require(digest(actions) == e["sealed"] and all(d == ds[k] for k,d in actions.items()),
                "Acted on a late request")
    require(summarize(rows, cfg, spec) == read(out / "summary.json"), "Live statistics changed")
