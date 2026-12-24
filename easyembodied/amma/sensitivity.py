"""Post-hoc order and preparation-cost sensitivity of frozen plans. Author ZZH."""
import argparse
from math import fsum, isclose
from pathlib import Path
from random import Random
from statistics import fmean

from ..config import read_config as read, require
from ..intervention.evaluation import percentile
from ..intervention.study import file_hash, write
from ..records import digest
from . import plans, transfer
from .routing import PAIRS
from .study import check_panel, read_rows

BLOCK = 4


def admitted(order, requests):
    """First request per disjoint block, with no carryover across blocks."""
    require(len(order) == len(requests) > 0 and len(order) % BLOCK == 0, "Partial quota block")
    for start in range(0, len(order), BLOCK):
        for i in order[start:start + BLOCK]:
            if requests[i]:
                yield i
                break


def prepare(rows, spec, base, name, *, test=False):
    """Use the recorded always-query advice, never refit a table or rerun a model."""
    plan = spec["tables"][base][name]
    modes, actions, requests = [], [], []
    local, gains = [], []
    for row in rows:
        d = row["decisions"][base + ("/always" if test else "_always")]
        require(d["queried"] and not d["late"], "Cannot assign unmeasured timing after expiry")
        slot = plans.partition(d["cheap"]["delta"], row["observation"]["displacement_mm"])
        mode = plan["table"][slot]
        before = d["cheap"]["action"]
        threshold = "inspect" if d["ratio"] > spec["threshold"] else "reuse"
        after = {"L": before, "J": d["action"], "T": threshold}[mode]
        modes.append(mode)
        actions.append((before, after))
        requests.append(mode != "L")
        a, b = (row["outcomes"][act] for act in (before, after))
        local.append((a["utility"], int(a["ok"]), int(before == "inspect")))
        gains.append((b["utility"] - a["utility"] - spec["query_fee"],
                      int(b["ok"]) - int(a["ok"]), int(after == "inspect") - int(before == "inspect")))
    if test:
        used = set(admitted(range(len(rows)), requests))
        for i, row in enumerate(rows):
            actual = row["decisions"][base + "/" + name]
            paid = i in used
            charge = plan["prep"] / len(rows) + paid * spec["query_fee"]
            require(not actual["late"] and actual["queried"] == paid and actual["charged"] == charge
                    and actual["mode"] == (modes[i] if paid else "L")
                    and actual["action"] == actions[i][paid], "Original transfer route changed")
    return requests, gains, tuple(map(fsum, zip(*local))), plan["prep"]


def evaluate(route, order):
    requests, gains, (utility, ok, checks), prep = route
    bought = [gains[i] for i in admitted(order, requests)]
    gain = fsum(x[0] for x in bought)
    return dict(operating=(utility + gain) / len(order), delta_net=(gain - prep) / len(order),
                mean_u=(utility + gain - prep) / len(order), calls=len(bought),
                successes=int(ok) + sum(x[1] for x in bought), inspections=int(checks) + sum(x[2] for x in bought))


def ranking(rows, spec, baseline, horizon, permutations):
    eligible = spec["eligible"]
    names = [*eligible, baseline]
    routes = {k: [prepare(rows, spec, b, k) for b in PAIRS] for k in names}
    cost = {k: fmean(route[3] for route in v) for k, v in routes.items()}
    results = {n: dict(wins=dict.fromkeys(eligible, 0), ties=0) for n in (0, len(rows), horizon)}
    for i, order in enumerate(permutations):
        op = {k: fmean(evaluate(r, order)["operating"] for r in v) for k, v in routes.items()}
        if not i:
            require(all(isclose(x, spec["selection_u"][k], abs_tol=1e-12, rel_tol=0) for k, x in op.items())
                    and max(eligible, key=op.get) == spec["winner"], "Original ranking changed")
        for n, item in results.items():
            scores = {k: u - (cost[k] / n if n else 0.) for k, u in op.items()}
            winner = max(eligible, key=scores.get)
            if i == 0:
                item.update(original=scores, winner=winner)
            else:
                item["wins"][winner] += 1
                item["ties"] += sum(scores[k] == scores[winner] for k in eligible) > 1
    return {str(n): v for n, v in results.items()}


def replay(rows, spec, baseline, measured, permutations):
    names = [*spec["eligible"], baseline, "empirical"]
    routes = {b + "/" + k: prepare(rows, spec, b, k, test=True) for b in PAIRS for k in names}
    samples = {key: [] for key in routes}
    for order in permutations:  # All methods and both views share this permutation.
        for key, route in routes.items():
            samples[key].append(evaluate(route, order))
    result = {}
    for key, (original, *draws) in samples.items():
        base = key.split("/")[0]
        reference = measured[base]["methods"][key]
        require(all(isclose(original[k], reference[k], rel_tol=0, abs_tol=1e-12)
                    for k in ("mean_u", "successes", "inspections", "calls")), "Original metrics changed")
        summary = {}
        for field in original:
            x = [r[field] for r in draws]
            summary[field] = dict(min=min(x), p05=percentile(x, .05), median=percentile(x, .5),
                                  p95=percentile(x, .95), max=max(x))
        result[key] = dict(original=original, shuffled=summary)
    return result


def analyze(cpu, fit, planning, *, draws=2000, seed=27911, rng="stdlib"):
    require(0 < draws <= 100000 and seed >= 0, "Invalid sampling settings")
    if rng == "numpy":
        import numpy as np
        stream = np.random.default_rng(seed)
        engine = "numpy " + np.__version__ + " " + type(stream.bit_generator).__name__
    else:
        require(rng == "stdlib", "Unknown random generator")
        stream, engine = Random(seed), "random.Random"

    def orders(n):
        yield range(n)
        for _ in range(draws):
            if rng == "numpy":
                yield stream.permutation(n).tolist()
            else:
                order = list(range(n))
                stream.shuffle(order)
                yield order

    cfg = read(planning / "spec.json")
    spec = plans.activate(argparse.Namespace(cpu=cpu, fit=fit, out=planning), cfg)
    calibration = read_rows(cpu / "calibration.jsonl")
    check_panel(dict(calibration=calibration), read(cpu / "manifest.json"))
    rank = [r for r in calibration if r["reset_seed"] in range(*cfg["selection"])]
    directory = planning / "transfer"
    meta, hashes = (read(directory / filename) for filename in ("manifest.json", "hashes.json"))
    rows = read_rows(directory / "evaluation.jsonl")
    cases = transfer.grid(cfg)
    require(meta["frozen"] == spec["sha256"] and meta["ordered"] == digest(cases)
            and cases == [(r["reset_seed"], r["force_n"]) for r in rows]
            and hashes["evaluation"] == file_hash(directory / "evaluation.jsonl")
            and hashes["summary"] == file_hash(directory / "summary.json")
            and not {r["family"] for r in rows} & {r["family"] for r in calibration}, "Changed transfer panel")
    dev = ranking(rank, spec, cfg["baseline"], len(rows), orders(len(rank)))
    test = replay(rows, spec, cfg["baseline"], read(directory / "summary.json"), orders(len(rows)))
    return dict(schema=1, author="ZZH", source=file_hash(__file__), frozen=spec["sha256"], transfer_hashes=hashes,
                scope="Post-hoc replay of fixed outcomes. No new trials, inference or timing measurements.",
                assumptions="Timely advice. First request per disjoint block. Percentiles describe order variation.",
                ranking="Average both views. Horizon 0 excludes table preparation. Ties follow frozen candidate order.",
                costs="Operating includes each query fee. Net includes table preparation. Delta compares against local.",
                query_fee=spec["query_fee"],
                sampling=dict(seed=seed, draws=draws, generator=engine, block=BLOCK, order="development then transfer"),
                development_n=len(rank), transfer_n=len(rows), frozen_winner=spec["winner"],
                development=dev, transfer=test)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("cpu", "fit", "planning", "out"):
        parser.add_argument("--" + field, required=True, type=Path)
    parser.add_argument("--rng", choices=("stdlib", "numpy"), default="stdlib")
    parser.add_argument("--draws", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=27911)
    args = vars(parser.parse_args(argv))
    out = args.pop("out")
    require(not out.exists() and not out.is_symlink(), "Choose a new output directory")
    require(not any(out.resolve().is_relative_to(args[k].resolve()) for k in ("cpu", "fit", "planning")),
            "Keep diagnostics outside sealed inputs")
    result = analyze(**args)
    out.mkdir(parents=True, exist_ok=False)
    write(out / "summary.json", result)
    print(result["scope"])
    for n, item in result["development"].items():
        print("Amortization horizon", n, "wins", item["wins"], "ties", item["ties"])
    for b in PAIRS:
        print(b, "frozen winner vs local", result["transfer"][b + "/" + result["frozen_winner"]]["shuffled"]["delta_net"])


if __name__ == "__main__":
    main()
