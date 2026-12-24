"""New paired MuJoCo rollouts under policies frozen before the first test layout."""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from random import Random
from time import perf_counter_ns

from ..config import read_config as read, require
from ..intervention import predict
from ..intervention.study import file_hash, label, utility, write
from ..records import digest, local_sources
from .opportunity import fork
from .plans import RULES, methods, partition
from .routing import PAIRS
from .study import configure, parents, read_rows, report, store

FILE = "easyembodied/amma/transfer.py"


def grid(cfg):
    pairs = [(s, f) for s in range(*cfg["transfer"]) for f in cfg["test_forces_n"]]
    require(len(pairs) % 4 == 0, "Incomplete planning quota blocks")
    Random(cfg["shuffle_seed"]).shuffle(pairs)
    return pairs


def pick(spec, base, name, slot, used):
    if name == "always":
        return "J", 0.
    if name == "local":
        return "L", 0.
    p = spec["tables"][base][name]
    return ("L" if used else p["table"][slot]), p["prep"]


def result(spec, base, cheap, mode, score, ratio, slot, prep, n, elapsed):
    late = elapsed > 40
    use = mode != "L" and not late
    prediction = score if use else cheap
    source = (PAIRS[base] if mode == "J" else "cut_jepa") if use else base
    return dict(action=prediction["action"], queried=mode!="L", late=late, source=source, mode=mode,
                reason="expired" if mode != "L" and late else mode, slot=slot, cheap=cheap, ms=elapsed,
                charged=prep / n + spec["query_fee"]*(mode!="L"), prep=prep/n, ratio=ratio, candidate=score)


def _init(fit):
    global _models
    configure()
    _models = parents(fit)


def _block(job):
    groups, spec, names, n, seed = job
    order = [(base, name) for base in PAIRS for name in names]
    rng = Random(seed)
    used = set()
    rows = []
    for layout, pulse in groups:
        evidence = []

        def commit(cue):
            rng.shuffle(order)
            decisions = {}
            for base, name in order:
                key = base + "/" + name
                start = perf_counter_ns()
                x = cue.observed
                cheap = predict(_models[base], x)
                slot = partition(cheap["delta"], x.displacement_mm)
                mode, prep = pick(spec, base, name, slot, key in used)
                score = ratio = None
                if mode != "L":
                    obs, trace, _ = cue.query()
                    ratio = obs.ratio
                    score = (predict(_models[PAIRS[base]], obs) if mode == "J" else
                             dict(action="inspect" if ratio > spec["threshold"] else "reuse"))
                elapsed = (perf_counter_ns()-start)/1e6
                if mode != "L":
                    evidence.append(trace)
                    used.add(key)
                decisions[key] = result(spec, base, cheap, mode, score, ratio, slot, prep, n, elapsed)
            return decisions

        row = fork(layout, pulse, commit)
        require(evidence and all(t == evidence[0] for t in evidence), "Mismatched JEPA trace")
        row["signals"] = evidence[0]
        rows.append(row)
    return rows


def summarize(rows, cfg, spec):
    r = {}
    for base in PAIRS:
        key = lambda k: base + "/" + k
        selected = spec["winner"]
        keys = [key(k) for k in (*RULES, *methods(cfg))]
        pairs = [(k, key("local")) for k in keys if k != key("local")]
        pairs += [(key(selected), key(k)) for k in ("empirical", cfg["baseline"])]
        data = report(rows, keys, pairs, cfg["bootstrap"])
        for k, m in data["methods"].items():
            m["amortized"] = rows[0]["decisions"][k]["prep"]
            m["operating_u"] = m["mean_u"] + m["amortized"]
        r[base] = data
    return r


def run(args, cfg, spec):
    out = args.out / "transfer"
    cases = grid(cfg)
    names = (*RULES, *methods(cfg))
    jobs = [(cases[i:i+4], spec, names, len(cases), cfg["shuffle_seed"]+i)
            for i in range(0, len(cases), 4)]
    out.mkdir(exist_ok=False)
    write(out / "manifest.json", dict(author="ZZH", source=local_sources(FILE), frozen=spec["sha256"],
                                      workers=args.workers, ordered=digest(cases), seed=cfg["shuffle_seed"]))
    with ProcessPoolExecutor(args.workers, mp_context=get_context("spawn"),
                             initializer=_init, initargs=(args.fit,)) as pool:
        rows, sha = store(out, "evaluation", pool.map(_block, jobs))
    summary = summarize(rows, cfg, spec)
    write(out / "summary.json", summary)
    write(out / "hashes.json", dict(evaluation=sha, summary=file_hash(out / "summary.json")))
    for base, data in summary.items():
        for name, m in data["methods"].items():
            print(name, m["successes"], m["calls"], m["inspections"],
                  round(m["mean_u"], 7), round(m["operating_u"], 7))


def verify(args, cfg, spec):
    from .verify import _window

    out = args.out / "transfer"
    meta = read(out / "manifest.json")
    cases = grid(cfg)
    models = parents(args.fit)
    require(meta["source"] == local_sources(FILE) and meta["frozen"] == spec["sha256"]
            and meta["ordered"] == digest(cases), "Changed transfer provenance")
    rows = read_rows(out / "evaluation.jsonl")
    hashes = read(out / "hashes.json")
    require(hashes["evaluation"] == file_hash(out / "evaluation.jsonl") and
            hashes["summary"] == file_hash(out / "summary.json"), "Altered transfer panel")
    used, families = set(), {}
    for i, (row, pair) in enumerate(zip(rows, cases, strict=True)):
        if not i%4:
            used.clear()
        x = row["observation"]
        full = _window(x, row["signals"], 72)
        require(pair == (row["reset_seed"], row["force_n"]) and
                families.setdefault(pair[0], row["family"]) == row["family"]
                and digest(x) == row["observation_sha256"] and row["label"] == label(row["outcomes"])
                and all(v["start"] == row["start"] and v["utility"] == utility(v, k)
                        for k, v in row["outcomes"].items()), "Invalid pairing")
        for base, partner in PAIRS.items():
            cheap = predict(models[base], x)
            slot = partition(cheap["delta"], x["displacement_mm"])
            for name in (*RULES, *methods(cfg)):
                key = base + "/" + name
                mode, prep = pick(spec, base, name, slot, key in used)
                d = row["decisions"][key]
                ratio, score = None, None
                if mode != "L":
                    used.add(key)
                    ratio = full["ratio"]
                    score = (predict(models[partner], full) if mode == "J" else
                             dict(action="inspect" if ratio > spec["threshold"] else "reuse"))
                expected = result(spec, base, cheap, mode, score, ratio, slot, prep, len(rows), d["ms"])
                require(d == expected and d["ms"] >= 0, "Altered planner selection")
    require(len(families) == len(set(families.values())), "Repeated layouts")
    require(read(out / "summary.json") == summarize(rows, cfg, spec), "Changed plan score")
