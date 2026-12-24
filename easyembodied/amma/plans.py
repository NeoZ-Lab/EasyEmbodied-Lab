"""Compile slow planner advice before a rollout. Compare at equal observation budgets."""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from math import isfinite
from random import Random
from statistics import fmean

from ..config import read_config as read, require
from ..intervention.study import file_hash, write
from ..records import digest, encode, local_sources
from . import remote
from .routing import PAIRS, load_gate, model_ids, seal
from .study import parents, read_rows

RULES = ("local", "always", "empirical")
TOOLS = ("L", "J", "T")
N = 12
SOURCES = ("easyembodied/amma/plans.py", "easyembodied/amma/planning.py",
           "easyembodied/amma/remote.py", "inference/deepseek_client.py")


def partition(delta, mm):
    require(isfinite(delta) and isfinite(mm) and mm >= 0, "Invalid planner state")
    return 4 * bisect_right([5., 15.], mm) + bisect_left([-.02, 0., .05], delta)


def methods(cfg):
    names = [cfg["baseline"], *cfg["candidates"]]
    require(len(names) == len(set(names)) and not set(names) & set(RULES)
            and 2 <= len(names) <= 6, "Invalid planner inventory")
    return names


def _check(cfg, meta):
    c = meta["plan"]
    require(cfg["support"][0] == c["calibration"][0] and cfg["support"][1] == cfg["selection"][0]
            and cfg["selection"][1] == c["calibration"][1] and cfg["support"][0] < cfg["support"][1]
            and cfg["selection"][0] < cfg["selection"][1], "Invalid planning split")
    seen = set(range(5600))
    for split in ("transfer", "live"):
        low, high = cfg[split]
        require(0 <= low < high < 100000 and (split != "live" or high-low <= 4), "Invalid planner layouts")
        require(not set(range(low, high)) & seen, "Planner test layouts must be disjoint")
        seen.update(range(low, high))
    require(len(cfg["live_forces_n"]) == 2 and len(set(cfg["test_forces_n"])) == len(cfg["test_forces_n"])
            and 0 < cfg["api_call_price"] < 1, "Unexpected planning budget")


def sample(row, base, cut):
    """Recover the three alternatives at the same decision from a calibration fork only."""
    d = row["decisions"][base + "_always"]
    c = d["cheap"]
    slot = partition(c["delta"], row["observation"]["displacement_mm"])
    th = "inspect" if d["ratio"] > cut else "reuse"
    actions = dict(L=c["action"], J=d["action"], T=c["action"] if d["late"] else th)
    utility = {k: row["outcomes"][a]["utility"] for k, a in actions.items()}
    return slot, utility


def aggregate(rows, base, cut):
    """Counts and total gains relative to the local decision, with no images or IDs."""
    groups = [dict(n=0, J=0., T=0.) for _ in range(N)]
    for r in rows:
        slot, outcomes = sample(r, base, cut)
        g = groups[slot]
        g["n"] += 1
        for k in ("J", "T"):
            g[k] += outcomes[k]-outcomes["L"]
    return groups


def empirical(groups, fee):
    choices = []
    for g in groups:
        estimates = dict(L=0., J=g["J"]/(g["n"]+8)-fee, T=g["T"]/(g["n"]+8)-fee)
        choices.append(max(TOOLS, key=estimates.get))
    return choices


def prompt(groups, fee, order, base):
    local = "surface features" if base == "surface" else "displacement magnitude"
    desc = {"L": "keep local decision", "J": "ask JEPA and use a learned value head",
            "T": "ask JEPA and use a threshold"}
    lines = [f"Choose the routing plan for a simulated grasp. The local policy uses {local}.",
             "There are 12 ordered contexts. The independent budget allows one JEPA call in four trials.",
             f"Each JEPA call costs {fee:.7f} units. Keep local if evidence is missing or gains are tied.",
             "For robustness divide each total gain below by (count + 8) then subtract the call cost for J and T.",
             "Local gain is zero. Choose the highest resulting net utility for each context.",
             "Option numbers: " + ", ".join(f"{i} = {k} ({desc[k]})" for i, k in enumerate(order)),
             "Rows are [count, J total gain, T total gain] before costs, compared to keeping local.",
             encode([[g["n"], round(g["J"], 7), round(g["T"], 7)] for g in groups]),
             "Return only a JSON array of 12 option numbers in the given row order. Each must be 0, 1 or 2."]
    return "\n".join(lines)


def reconcile(a, b, groups):
    valid = (a["status"] == b["status"] == "ok" and a.get("version") == b.get("version")
             and a.get("fingerprint") == b.get("fingerprint"))
    first = a["choices"] if valid else [None]*N
    second = b["choices"] if valid else [None]*N
    actual = [x if x == y and x is not None and g["n"] else "L"
              for x, y, g in zip(first, second, groups, strict=True)]
    return dict(table=actual, valid=valid, splits=sum(x != y for x, y in zip(first, second)) if valid else None,
                ms=a["ms"] + b["ms"])


def score(rows, base, table, cut, fee):
    gains = []
    for i, row in enumerate(rows):
        if i % 4 == 0:
            used = False
        slot, outcome = sample(row, base, cut)
        choice = "L" if used else table[slot]
        used |= choice != "L"
        gains.append(outcome[choice] - (fee if choice != "L" else 0.))
    return fmean(gains)


def development(args, cfg):
    require(args.cpu and args.fit, "Supply the frozen CPU study and Panda fit")
    meta = read(args.cpu / "manifest.json")
    _check(cfg, meta)
    models = parents(args.fit)
    gate = load_gate(args.cpu / "gate.json", models)
    path = args.cpu / "calibration.jsonl"
    require(gate["calibration"] == file_hash(path) and gate["models"] == model_ids(models)
            and file_hash(args.fit / "freeze.json") == meta["parent"], "Changed study parents")
    cut = read(args.fit / "freeze.json")["cuts"]["jepa"]
    rows = read_rows(path)
    support, rank = ([r for r in rows if r["reset_seed"] in range(*cfg[s])] for s in ("support", "selection"))
    require(len(support) + len(rank) == len(rows) and len(rank) % 4 == 0 and
            not {r["family"] for r in support} & {r["family"] for r in rank}, "Development leakage")
    groups = {base: aggregate(support, base, cut) for base in PAIRS}
    return dict(groups=groups, threshold=cut, query_fee=gate["fee"], models=gate["models"],
                parent=gate["sha256"], spec=digest(cfg), sources=local_sources(*SOURCES)), rank


def compile_plan(cfg, spec, ranking, replies):
    fee = spec["query_fee"]
    table, performance, eligible = {}, {}, []
    for base in PAIRS:
        group = spec["groups"][base]
        choices = table[base] = {}
        for name in methods(cfg):
            a, b = (replies[base, name, i] for i in (0, 1))
            choices[name] = reconcile(a, b, group)
            choices[name]["prep"] = 2 * cfg["api_call_price"] + .004*choices[name]["ms"]/1000
        choices["empirical"] = dict(table=empirical(group, fee), valid=True, prep=0.)
    for name in methods(cfg):
        performance[name] = fmean(score(ranking, b, table[b][name]["table"], spec["threshold"], fee)
                                  for b in PAIRS)
        if name in cfg["candidates"] and all(table[b][name]["valid"] for b in PAIRS):
            eligible.append(name)
    require(eligible, "No Qwen endpoint provided valid paired schedules")
    winner = max(eligible, key=performance.get)
    return seal(dict(**spec, tables=table, selection_u=performance, eligible=eligible, winner=winner))


def plan(args, cfg):
    out = args.out
    probed = read(out / "probe.json")
    require(probed["config"] == digest(cfg), "Changed API configuration")
    spec, ranking = development(args, cfg)
    gateway = remote.Gateway(cfg["timeout_s"])
    jobs = [(base, name, i) for base in PAIRS for name in methods(cfg) for i in (0, 1)]
    Random(cfg["shuffle_seed"]).shuffle(jobs)
    replies = {}
    write(out / "inputs.json", spec)
    with (out / "generation.jsonl").open("x", encoding="utf-8") as f:
        for base, name, i in jobs:
            version = probed["responses"][name].get("version")
            require(version, "Missing endpoint identity in format probe")
            order = list(TOOLS[::(-1 if i else 1)])
            text = prompt(spec["groups"][base], spec["query_fee"], order, base)
            record = remote.ask(gateway, cfg, name, text, N, order, revision=version)
            replies[base, name, i] = record
            f.write(encode(dict(base=base, name=name, order=i, reply=record)) + "\n")
            f.flush()
            print(base, name, i, record["status"], round(record["ms"]), flush=True)
    selected = compile_plan(cfg, spec, ranking, replies)
    write(out / "frozen.json", selected)
    print("Selected on development only", selected["winner"], selected["selection_u"])


def activate(args, cfg):
    out = args.out
    spec, rank = development(args, cfg)
    require(spec == read(out / "inputs.json"), "Changed planner inputs or sources")
    replies = {}
    for row in read_rows(out / "generation.jsonl"):
        key = (row["base"], row["name"], row["order"])
        require(key not in replies, "Duplicate prompt")
        replies[key] = row["reply"]
    require(len(replies) == 4 * len(methods(cfg)), "Missing recommendation")
    frozen = compile_plan(cfg, spec, rank, replies)
    require(frozen == read(out / "frozen.json"), "Changed compiled policies")
    return frozen


def transfer(args, cfg):
    from . import transfer as study
    study.run(args, cfg, activate(args, cfg))


def live(args, cfg):
    from . import live as study
    study.run(args, cfg, activate(args, cfg))


def verify(args, cfg):
    from . import transfer as tx, live as rt
    frozen = activate(args, cfg)
    tx.verify(args, cfg, frozen)
    rt.verify(args, cfg, frozen)
    print("Verified local replay of frozen model outputs, timed consultations and statistical reports")
