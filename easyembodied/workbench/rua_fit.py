"""Export a portable Fast-RUA threshold lesson from two read-only evidence trees. Author ZZH."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from math import fsum, isclose
from pathlib import Path

ARMS = ("uncapped", "surface", "blind")
FILES = ("manifest.json", "collection.json", "physics.jsonl", "requests.jsonl", "votes.jsonl",
         "replay.jsonl", "summary.json", "card.json")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def encode(value):
    return json.dumps(value, allow_nan=False, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def evidence(path, *, test):
    """Read only known filenames. Check the bytes we actually decode."""
    path = Path(path)
    if not (path / "hashes.json").exists():
        path = path / "run"
    hashes = json.loads((path / "hashes.json").read_bytes())
    files = (*FILES, "development.json") if test else FILES
    require(set(hashes) == set(files), "Unexpected evidence inventory")
    data = {"hashes": hashes}
    for filename in files:
        raw = (path / filename).read_bytes()
        require(sha256(raw).hexdigest() == hashes[filename], "Hash mismatch for " + filename)
        if filename in ("requests.jsonl", "card.json", "collection.json"):
            continue
        data[filename.split(".")[0]] = ([json.loads(s) for s in raw.splitlines()]
                                       if filename.endswith(".jsonl") else json.loads(raw))
    return data


def panel(data, model, *, test):
    """Trace each displayed preference to two recorded ballots and both native outcomes."""
    physical = {r["id"]: r for r in data["physics"]}
    ballots = {r["digest"]: r for r in data["votes"][1:]}
    cases = data["replay"]
    require(len(ballots) == len(data["votes"]) - 1, "Duplicate request")
    require(len(cases) == len(physical) == len(data["physics"]) == len({r["id"] for r in cases}),
            "Unpaired case")
    points = []
    for row in cases:
        case = physical[row["id"]]
        paths = case["outcomes"]
        require(paths == row["outcomes"] and row["start"] == case["start"]
                and row["layout"] == case["reset_seed"] and row["force_n"] == case["force_n"]
                and row["tick"] == case["tick"] == 72, "Mismatched snapshot")
        scores = {}
        for arm in ARMS:
            vote = row["votes"][arm]
            key = vote["input" if test else "input_sha256"]
            ballot = ballots[key]
            require(key == case["frozen"][arm] and ballot["status"] == "ok"
                    and ballot["model_sha256"] == model, "Input or model mismatch")
            pair = [run["scores"]["inspect"] for run in ballot["runs"]]
            require(len(pair) == 2 and all(0 <= p <= 1 for p in pair), "Invalid ballots")
            a, b = pair
            if test:
                require(vote["scores"] == dict(normal=a, reverse=b, mean=(a + b) / 2), "Score mismatch")
            else:
                require(vote["inspect_scores"] == pair, "Development score mismatch")
            scores[arm] = pair
        for action in ("inspect", "reuse"):
            path = paths[action]
            cost = .004 * (path["seconds"] if path["ok"] else 64) + .025 * (action == "inspect")
            cost += .005 * path["realigns"] + .04 * path["violations"]
            require(path["start"] == case["start"]
                    and isclose(path["utility"], int(path["ok"]) - cost, abs_tol=1e-12),
                    "Branch start or utility mismatch")
        points.append(dict(layout=row["layout"], force=row["force_n"], scores=scores,
                           ok=[paths[a]["ok"] for a in ("reuse", "inspect")],
                           u=[paths[a]["utility"] for a in ("reuse", "inspect")]))
    return points


def mean(row, arm):
    return sum(row["scores"][arm]) / 2


def measure(rows, decisions):
    return dict(checks=sum(decisions),
                successes=sum(r["ok"][a] for r, a in zip(rows, decisions)),
                utility=fsum(r["u"][a] for r, a in zip(rows, decisions)) / len(rows))


def fit(rows, arm):
    """Recompute the original development-only search independently of the test outcomes."""
    values = sorted({mean(r, arm) for r in rows})
    cuts = [-1., *((a + b) / 2 for a, b in zip(values, values[1:])), values[-1]]
    curve = [dict(threshold=cut, **measure(rows, [mean(r, arm) > cut for r in rows])) for cut in cuts]
    winner = max(curve, key=lambda p: (p["utility"], -p["checks"], p["threshold"]))
    return dict(**winner, candidates=len(curve), curve=curve)


def build(study, dev):
    new = evidence(study, test=True)
    old = evidence(dev, test=False)
    plan, source = new["manifest"], new["development"]
    require(sha256(encode(source).encode()).hexdigest() == plan["development"]
            and source["hashes"] == old["hashes"] and source["model"] == plan["model"],
            "Wrong development evidence")
    train = panel(old, plan["model"], test=False)
    rows = panel(new, plan["model"], test=True)
    for points, layouts, forces in ((train, range(8000, 8012), (0, .7, 1.06)),
                                    (rows, range(8200, 8224), (0, .4, .55, .7, 1.35))):
        require(sorted((r["layout"], r["force"]) for r in points) ==
                [(layout, f) for layout in layouts for f in forces], "Unexpected panel")
    require(all(r["ok"][1] for r in rows), "This lesson assumes every recorded inspection succeeds")
    fits = {}
    rules = {"inspect": [True] * len(rows), "reuse": [False] * len(rows)}
    for arm in ARMS:
        locked = fit(train, arm)
        require(locked == plan["fits"][arm + "_mean"], "Development fit mismatch")
        fits[arm] = {k: v for k, v in locked.items() if k != "curve"}
        for name, cut in (("_mean_fit", locked["threshold"]), ("_mean_05", .5)):
            rules[arm + name] = [mean(r, arm) > cut for r in rows]
    for key, decisions in rules.items():
        require(["inspect" if a else "reuse" for a in decisions] ==
                [r["actions"][key] for r in new["replay"]], "Recorded action mismatch")
        got = measure(rows, decisions)
        ref = new["summary"]["all"]["methods"][key]
        require((got["checks"], got["successes"]) == (ref["inspections"], ref["successes"])
                and isclose(got["utility"], ref["mean_u"], abs_tol=1e-12), "Summary mismatch")
    return dict(fits=fits, nDev=len(train), rows=sorted(rows, key=lambda r: (r["force"], r["layout"])),
                hashes=[d["hashes"]["replay.jsonl"] for d in (old, new)])


def render(payload):
    template = Path(__file__).with_name("rua_fit.html").read_text(encoding="utf-8")
    return template.replace("<!--EVIDENCE-->", encode(payload).replace("<", r"\u003c"))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study", required=True, type=Path, help="Calibration run or its parent")
    parser.add_argument("--dev", type=Path, help="Original study run (default: dev beside run)")
    parser.add_argument("--out", type=Path, required=True, help="New standalone HTML file")
    args = parser.parse_args(argv)
    root = args.study.parent if (args.study / "hashes.json").exists() else args.study
    page = render(build(args.study, args.dev or root / "dev"))
    with args.out.open("x", encoding="utf-8") as f:
        f.write(page)
    print(args.out)


if __name__ == "__main__":
    main()
