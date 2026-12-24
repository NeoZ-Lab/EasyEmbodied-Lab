"""Post-hoc call allocation on a sealed CPU stream. Offline replay only. Author ZZH."""
import argparse
from math import fsum
from pathlib import Path
from random import Random
from statistics import fmean

from ..config import read_config, require
from ..intervention.evaluation import percentile
from ..intervention.study import file_hash, write
from .routing import PAIRS
from .study import check_panel, read_rows

BLOCK = 4
SEED = 8120
DRAWS = 10000


def _score(row, decision):
    # The committed action includes the actual fallback on expiry. Charge even a late call.
    path = row["outcomes"][decision["action"]]
    return path["utility"] - decision["charged"], int(path["ok"])


def replay(rows, base, fee, draws=DRAWS):
    """Condition on the original order and either the exact occupied blocks or just their count."""
    n = len(rows)
    require(n > 0 and n % BLOCK == 0, "Expected complete four-case blocks")
    require(draws > 0 and fee >= 0, "Invalid replay parameters")
    blocks = range(n // BLOCK)
    chosen, late, mismatch = [], [], []
    free, paid, actual = [], [], []
    for i, r in enumerate(rows):
        never, always, adaptive = (r["decisions"][base + "_" + k] for k in ("never", "always", "adaptive"))
        require(not never["queried"] and always["queried"] and never["charged"] == 0
                and always["charged"] == fee and adaptive["charged"] == fee * adaptive["queried"]
                and never["cheap"] == always["cheap"] == adaptive["cheap"], "Mismatched CPU arms")
        for d in (never, always, adaptive):
            used = d["candidate"] if d["queried"] and not d["late"] else d["cheap"]
            require(d["action"] == used["action"], "Inconsistent committed action or fallback")
        if always["late"]:
            late.append(i)
        if adaptive["queried"]:
            chosen.append(i)
            require(adaptive["candidate"] == always["candidate"], "Different advice on the same input")
            if always["late"] != adaptive["late"]:
                mismatch.append(r["id"])
        free.append(_score(r, never))
        paid.append(_score(r, always))
        actual.append(_score(r, adaptive))

    active = {i // BLOCK for i in chosen}
    calls = len(chosen)
    require(calls == len(active), "Multiple adaptive calls in one block")
    gains = [a - b for (a, _), (b, _) in zip(paid, free)]
    wins = [a - b for (_, a), (_, b) in zip(paid, free)]
    free_u, free_ok = map(fsum, zip(*free))
    actual_u, actual_ok = map(fsum, zip(*actual))
    actual_gain = fsum(a - b for (a, _), (b, _) in zip(actual, free))

    def control(same_blocks):
        # Marginal call probabilities suffice for linear expectations. Sampling respects
        # the one-per-block constraint and the exact number of purchases on every draw.
        eligible = sorted(active) if same_blocks else blocks
        p = [int(i // BLOCK in active) / BLOCK if same_blocks else calls / n for i in range(n)]
        gain = fsum(q * g for q, g in zip(p, gains))
        successes = free_ok + fsum(q * w for q, w in zip(p, wins))
        rng = Random(SEED)
        gaps = []
        for _ in range(draws):
            picked = eligible if same_blocks else rng.sample(eligible, calls)
            sampled = fsum(gains[b * BLOCK + rng.randrange(BLOCK)] for b in picked)
            gaps.append((actual_gain - sampled) / n)
        return dict(calls=calls, mean_u=(free_u + gain) / n, successes=successes,
                    late_calls=fsum(p[i] for i in late),
                    adaptive_minus_expected=dict(mean_u=(actual_gain - gain) / n,
                                                 successes=actual_ok - successes),
                    sampled_gap=dict(mean_u=fmean(gaps),
                                     central95=[percentile(gaps, q) for q in (.025, .975)]))

    return dict(adaptive=dict(calls=calls, mean_u=actual_u / n, successes=int(actual_ok)),
                always_late_ids=[rows[i]["id"] for i in late], expiry_mismatch_ids=mismatch,
                adaptive_reusing_always=dict(mean_u=(free_u + fsum(gains[i] for i in chosen)) / n,
                                             successes=int(free_ok) + sum(wins[i] for i in chosen)),
                same_blocks=control(True), random_blocks=control(False))


def analyze(study):
    hashes = read_config(study / "hashes.json")
    files = ("manifest.json", "gate.json", "calibration.jsonl", "evaluation.jsonl", "summary.json")
    require(hashes == {k: file_hash(study / k) for k in files}, "Study file hash mismatch")
    meta = read_config(study / "manifest.json")
    require(meta["kind"] == "cpu" and meta["plan"]["query_quota"] == 1 / BLOCK, "Expected CPU study")
    rows = read_rows(study / "evaluation.jsonl")
    check_panel(dict(evaluation=rows), meta)
    fee = read_config(study / "gate.json")["fee"]
    routes = {base: replay(rows, base, fee) for base in PAIRS}
    methods = read_config(study / "summary.json")["all"]["methods"]
    for base, result in routes.items():
        measured = methods[base + "_adaptive"]
        require(all(measured[k] == v for k, v in result["adaptive"].items()), "Adaptive score drift")
    return dict(author="ZZH", schema=1, study=hashes, source=file_hash(__file__),
                scope="Post-hoc offline call allocation replay. No additional independent trials.",
                n=len(rows), blocks=len(rows) // BLOCK, block_size=BLOCK, fee=fee,
                same_blocks="One uniform case in each block with an actual adaptive call.",
                random_blocks="Uniform blocks without replacement, then one uniform case per block.",
                timing="Replay the recorded always action and charge, including expired calls.",
                sampling=dict(seed=SEED, draws=DRAWS,
                              quantity="Adaptive minus random mean utility on the fixed stream.",
                              central95="Allocation percentiles only. No population inference."),
                routes=routes)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study", type=Path, required=True, help="Sealed CPU study directory")
    parser.add_argument("--out", type=Path, required=True, help="New diagnostic directory")
    args = parser.parse_args(argv)
    result = analyze(args.study)
    args.out.mkdir(parents=True, exist_ok=False)
    write(args.out / "summary.json", result)
    print(result["scope"])
    for base, route in result["routes"].items():
        for name in ("same_blocks", "random_blocks"):
            control = route[name]
            print(base, name, "calls", control["calls"], "expected successes", control["successes"],
                  "expected utility", control["mean_u"], "adaptive gap", control["adaptive_minus_expected"]["mean_u"],
                  "always late", len(route["always_late_ids"]), "expiry mismatches", len(route["expiry_mismatch_ids"]))


if __name__ == "__main__":
    main()
