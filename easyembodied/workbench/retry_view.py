"""Export a silent G1 retry lesson from archived paired contact trials. Author ZZH."""
from __future__ import annotations

import argparse
import gzip
from hashlib import sha256
import json
from math import isclose
from pathlib import Path
from statistics import fmean

from ..data import FIRST_ONSET, MIDI

MAIN = ("clean", "jam", "drop", "mixed")
DELAYED = ("delayed_lock", "delayed_drop")
SEEDS = (17, 41, 83)
PPO = tuple("ppo-" + str(seed) for seed in SEEDS)
MASKED = tuple("masked-" + str(seed) for seed in SEEDS)
METHODS = ("gru", "clock", "rule", *PPO)
SLOTS = (2, 5, 9, 13)


def check(valid, message):
    if not valid:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def contacts(targets, outcome):
    """Audit physical matches with the same two-tick window as the original scorer."""
    matched = set()
    for t, key in outcome["onsets"]:
        hits = [i for i, (start, j) in enumerate(targets)
                if abs(t-start) <= 2 and MIDI[j] == key and i not in matched]
        check(len(hits) <= 1, "Ambiguous contact")
        matched.update(hits)
    tp, n = len(matched), len(outcome["onsets"])
    f1 = 2 * tp / (len(targets) + n)
    check((outcome["tp"], outcome["fp"], outcome["fn"], outcome["f1"], outcome["ok"]) ==
          (tp, n-tp, len(targets)-tp, round(f1, 4), f1 >= .9 and not outcome["fall"]),
          "Contact counts disagree with recorded F1")
    return matched, f1


def decisions(stream, period, method, delayed):
    """Check eligibility and edge memory using only information available before a choice."""
    down = (False,) * len(MIDI)
    events = {}
    seen = False
    for i, frame in enumerate(stream[:-1]):
        obs = frame["observation"]
        prior = down
        down = tuple(x > .018 if was else x >= .036
                     for x, was in zip(obs["angle_rad"], prior, strict=True))
        age, j = obs["phase"], obs["current"]
        if age == 0:
            seen = False
        if j is not None and age:
            seen |= down[j] and not prior[j]
        slot, offset = divmod(i + 1 - FIRST_ONSET, period)
        eligible = (j is not None and age and age >= (2 if delayed else 1) and slot not in events
                    and obs["previous"][j] and not down[j] and frame["proposal"][j])
        gate = frame["gate"]
        check(bool(gate) == bool(eligible), "Eligibility mismatch")
        if not gate:
            continue
        check((gate["phase"], gate["tick"], gate["key"], gate["seen"]) == (offset, i+1, j, seen)
              and age == offset and gate["action"] in ("keep", "release"), "Wrong gate observation")
        stop = gate["action"] == "release"
        check(bool(frame["intent"][j]) != stop, "Decision did not reach requested action")
        expected = {"gru": False, "clock": age >= 2, "rule": seen or age > 2}
        if method in expected:
            check(stop == expected[method], "Incorrect baseline choice")
        else:
            probability = gate["release_probability"]
            check(0 <= probability <= 1 and stop == (probability > .5), "Inconsistent actor choice")
        events[slot] = dict(age=age, seen=seen, stop=stop)
    return events


def summarize_case(record):
    """Retain anonymous aggregates per selected slot. Never copy targets, keys or raw traces."""
    delayed = record["panel"] in DELAYED
    methods = (*METHODS, *MASKED) if delayed else METHODS
    streams, states = record["streams"], record["outcomes"]
    targets, step = record["score"], record["step"]
    check(set(streams) == set(states) == {*methods, "expert"}, "Incomplete paired controllers")
    check(len({r["start"] for r in states.values()}) == 1 and all(
        s[0]["observation"] == streams["gru"][0]["observation"] for s in streams.values()),
        "Initial conditions differ")
    check(len(targets) == 16 and all(t == FIRST_ONSET + i*step and 0 <= j < len(MIDI)
                                     for i, (t, j) in enumerate(targets)), "Unexpected slot layout")
    slots = (5,) if delayed else SLOTS
    tracks = {}
    for name in methods:
        result, stream = states[name], streams[name]
        check(len(stream) == result["end"] + 1 and not result["fall"], "Incomplete trace")
        matched, f1 = contacts(targets, result)
        events = decisions(stream, step, name, delayed)
        if delayed:
            check(events[5]["age"] == 2, "Timing diagnostic changed")
        details = []
        for slot in slots:
            start, j = targets[slot]
            count = sum(start <= t < start + step and key == MIDI[j] for t, key in result["onsets"])
            details.append(dict(count=count, hit=slot in matched, **events.get(slot, {})))
        tracks[name] = dict(f1=f1, passed=result["ok"], fp=result["fp"], fn=result["fn"],
                            decisions=len(events), stops=sum(e["stop"] for e in events.values()),
                            slots=details)
    for name in PPO:
        check(all(states[name][k] == states["rule"][k] for k in
                  ("intended_sha256", "action_sha256", "final")) and tracks[name] == tracks["rule"],
              "Recorded PPO and contact-rule equivalence changed")
    return dict(panel=record["panel"], period=step, slots=[s+1 for s in slots], tracks=tracks)


def audit(rows, summary):
    check(len(rows) == summary["n"] and summary["families"] == 24, "Panel count mismatch")
    for name, ref in summary["all"].items():
        if name == "expert":
            continue
        group = [v for row in rows for k, v in row["tracks"].items() if k.split("-")[0] == name]
        check(len(group) == ref["n"] and isclose(fmean(t["f1"] for t in group), ref["f1"], abs_tol=1e-12),
              "Mean F1 mismatch")
        for key, field in (("passed", "ok"), ("fp", "fp"), ("fn", "fn"),
                           ("decisions", "opportunities"), ("stops", "release")):
            check(sum(t[key] for t in group) == ref[field], "Total mismatch for " + field)


def build(root):
    root = Path(root)
    run = root / "study" if (root / "study").is_dir() else root
    summary = read(run / "summary.json")
    design = read(run / "evaluation.json")
    for file, key in (("plan", "plan"), ("freeze", "frozen")):
        digest = sha256((run / (file + ".json")).read_bytes()).hexdigest()
        check(digest == summary[key] == design[file], "Evaluation plan or freeze changed")
    cases = []
    for split, panels, periods in (("deferred", DELAYED, (8,)), ("test", MAIN, (6, 8, 10, 12))):
        index = read(run / (split + ".json"))
        hashes = index.pop("cases")
        check(index == read(run / split / "design.json") and index["split"] == split and
              index["frozen"] == design["freeze"] and index["sources"] == design["sources"],
              "Unmatched evaluation index")
        rows = []
        for family in range(24):
            parent = f"test-{family:02d}"
            for step in periods:
                for panel in panels:
                    key = f"{parent}-s{step}-{panel}"
                    raw = (run / split / (key + ".json.gz")).read_bytes()
                    check(sha256(raw).hexdigest() == hashes[key], "Changed paired record " + key)
                    data = json.loads(gzip.decompress(raw))
                    check((data["family"], data["id"], data["step"], data["panel"]) ==
                          (parent, key, step, panel), "Wrong paired condition")
                    rows.append(dict(family=family, **summarize_case(data)))
        check(len(rows) == len(hashes), "Unexpected extra records")
        audit(rows, summary[split])
        cases.extend(rows)
    return dict(rows=cases, seeds=SEEDS)


def render(payload):
    encoded = json.dumps(payload, sort_keys=True, allow_nan=False, separators=(",", ":"))
    template = Path(__file__).with_name("retry_view.html").read_text(encoding="utf-8")
    return template.replace("<!--RECORDS-->", encoded.replace("<", r"\u003c")).encode()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study", type=Path, required=True, help="Experiment root containing study/")
    parser.add_argument("--out", type=Path, help="Defaults to index.html in the experiment root")
    parser.add_argument("--verify", action="store_true", help="Rebuild in memory and check existing HTML")
    args = parser.parse_args(argv)
    path = args.out or args.study / "index.html"
    page = render(build(args.study))
    if args.verify:
        check(path.read_bytes() == page, "Page differs from the paired records or template")
    else:
        with path.open("xb") as out:
            out.write(page)
    print("Verified" if args.verify else "Created", path, len(page), "bytes", sha256(page).hexdigest())


if __name__ == "__main__":
    main()
