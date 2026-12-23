"""Rebuild the public measurement subset from a local recording archive."""

import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path

from .evaluation import GROUPS, HZ, IDS, observation, require, summarize, validate_outcomes
from .policy import MENUS, combine, references


def digest(data):
    return hashlib.sha256(data).hexdigest()


def extract_input(case):
    """Whitelist scalars and menu scores. Leave images, prompts and weights behind."""
    evidence = case["evidence"]
    raw = json.dumps(evidence, sort_keys=True, separators=(",", ":"), allow_nan=False)
    require(digest(raw.encode()) == case["digest"], "Evidence digest differs")
    hand = case["hand"]
    robot = "g1" if hand else "panda"
    menu = MENUS[robot]
    trace = case["latent"]
    require(trace[-1]["f"] == case["frame"], "Wrong decision boundary")
    for item in trace:
        values = zip(item["predicted"], item["observed"], strict=True)
        mse = sum((a - b) ** 2 for a, b in values) / len(item["predicted"])
        require(item["issued"] + 3 == item["f"] and
                math.isclose(mse ** .5, item["rmse"], abs_tol=1e-6), "Invalid forecast data")
    if hand:
        error = sum(point["rmse"] for point in trace[-4:]) / 4
        ratio = round(error / trace[-1]["threshold"], 5)
        require(ratio == evidence["ratio"], "G1 signal differs")
    else:
        ratios = [round(min(6, v["rmse"] / v["threshold"]), 3) for v in trace[-19:]]
        ratio = max(ratios)
        require(ratios == evidence["scores"] and ratio == evidence["peak"], "Panda signal differs")

    record = dict(robot=robot, ratio=ratio, gap_mm=evidence.get("gap"), offset_mm=evidence.get("offset"))
    for prompt in ("with", "without"):
        vectors = []
        for vote, order in zip(case["ballots"][prompt], (menu, menu[::-1]), strict=True):
            scores = vote["scores"]
            require(tuple(vote["order"]) == order and set(scores) == set(menu), "Unexpected menu")
            require(max(order, key=scores.get) == vote["choice"], "Vote differs")
            vectors.append([scores[a] for a in order])
        record[prompt + "_jepa"] = vectors
    return record


def extract_paths(case, entry):
    result = {}
    require(set(case["paths"]) == set(entry["paths"]), "Different branch menus")
    for name, branch in case["paths"].items():
        expected = entry["paths"][name]
        tail = branch["tail"]
        require(all(expected[k] == branch[k] for k in ("ok", "seconds", "end")), "Result differs")
        require(len(tail) == branch["end"] - case["frame"] and
                all(v["f"] == i for i, v in enumerate(tail, case["frame"] + 1)), "Skipped frames")
        require(tail[-1]["t"] == branch["seconds"] == branch["end"] / HZ and
                branch["ok"] == (tail[-1]["result"] == "success"), "Terminal state differs")
        result[name] = dict(ok=branch["ok"], end_frame=branch["end"])
    return result


def verify(index, records, outcomes):
    validate_outcomes(records, outcomes)
    decisions = {key: references(obs) for key, obs in records.items()}
    for key, actions in decisions.items():
        expected = index["cases"][key]["methods"]
        require(actions == {k: v["action"] for k, v in expected.items()}, f"Choice differs in {key}")
        for mode in ("mixed", "mask", "no_jepa"):
            reason = combine(records[key], mode=mode)[1]
            require(reason == expected[mode]["reason"], f"Guard differs in {key}")
    for group, rows in summarize(decisions, outcomes).items():
        for method, row in rows.items():
            stats = index["stats"][group][method]
            pair = index["paired"][group][method]
            # The studio reports mixed minus the alternative. The CLI reverses this.
            require((row["n"], row["successes"]) == (stats["n"], stats["ok"]) and
                    round(row["mean_success_s"], 2) == stats["mean"] and
                    set(row["changed"]) == set(pair["changed"]) and
                    set(row["wins"]) == set(pair["harmed"]) and
                    set(row["losses"]) == set(pair["helped"]) and
                    row["both"] == pair["both"] and round(-row["mean_saved_s"], 3) == pair["saved"],
                    f"Summary differs for {group}/{method}")


def build(source):
    raw = (source / "index.json").read_bytes()
    index = json.loads(raw)
    require(index["schema"] == 1 and set(index["cases"]) == set(IDS), "Unexpected index")
    inputs, outcomes = {}, {}
    for key in IDS:
        entry = index["cases"][key]
        blob = (source / (key + ".bin.gz")).read_bytes()
        require(len(blob) == entry["bytes"] and digest(blob) == entry["sha"], f"Invalid blob {key}")
        case = json.loads(gzip.decompress(blob))
        require(case["source"] == "record" and case["id"] == key and case["hz"] == HZ and
                case["frame"] == (546 if key in GROUPS["g1"] else 72) and
                all(case[k] == entry[k] for k in ("frame", "hand", "start", "digest", "methods")),
                f"Wrong recording {key}")
        inputs[key] = extract_input(case)
        outcomes[key] = extract_paths(case, entry)
    verify(index, {k: observation(v) for k, v in inputs.items()}, outcomes)
    return {
        "inputs.json": encode(raw, {"menus": MENUS}, inputs),
        "outcomes.json": encode(raw, {"hz": HZ}, outcomes),
    }


def encode(source, metadata, cases):
    """Keep each case on its own line so individual measurements can be reviewed."""
    header = json.dumps({"source_index_sha256": digest(source), **metadata})
    lines = [f'  "{key}": {json.dumps(case, allow_nan=False)}' for key, case in cases.items()]
    return (header[:-1] + ', "cases": {\n' + ",\n".join(lines) + "\n}}\n").encode()


def main():
    parser = argparse.ArgumentParser(prog="python -m first_lab.export", description=__doc__)
    parser.add_argument("source", type=Path, help="Directory containing index.json and *.bin.gz")
    parser.add_argument("--check", action="store_true", help="Compare bytes without writing")
    args = parser.parse_args()
    target = Path(__file__).parent / "data"
    for filename, content in build(args.source).items():
        path = target / filename
        if args.check:
            require(path.read_bytes() == content, f"Rebuild differs for {filename}")
        else:
            target.mkdir(exist_ok=True)
            path.write_bytes(content)
        print(filename, len(content), "bytes", digest(content))


if __name__ == "__main__":
    main()
