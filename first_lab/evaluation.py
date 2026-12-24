"""Plan first, open outcomes second, compare only matched recorded actions."""

import json
import math
from importlib.resources import files

from .policy import MENUS, Ballot, Observation, references

HZ = 25
PANDA = (*range(8), *range(440, 456))
GROUPS = {
    "normal": tuple(f"normal-{i}" for i in PANDA),
    "shift": tuple(f"shift-{i}" for i in PANDA),
    "g1": tuple(f"g1-{i}" for i in range(60)),
}
IDS = tuple(key for group in GROUPS.values() for key in group)


def start_group(key):
    """Keep related starts together for any later grouped analysis."""
    family, index = key.split("-")
    return f"g1-start-{int(index) // 5}" if family == "g1" else f"panda-start-{index}"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def number(x):
    return type(x) in (int, float) and math.isfinite(x)


def read_data(name):
    data = files("first_lab").joinpath("data", name).read_text(encoding="utf-8")
    return json.loads(data)


def observation(record):
    """Allow only decision-time fields and two score vectors per prompt."""
    allowed = {"robot", "ratio", "gap_mm", "offset_mm", "with_jepa", "without_jepa"}
    require(set(record) == allowed, "Unexpected observation fields")
    robot, ratio = record["robot"], record["ratio"]
    gap, offset = record["gap_mm"], record["offset_mm"]
    require(robot in MENUS and number(ratio) and ratio >= 0, "Invalid robot or ratio")
    if robot == "g1":
        require(number(gap) and gap >= 0 and (offset is None or number(offset)), "Invalid geometry")
    else:
        require(gap is None and offset is None, "Unexpected Panda geometry")

    def parse(scores, order):
        require(len(scores) == len(order) and all(number(v) and 0 <= v <= 1 for v in scores)
                and abs(sum(scores) - 1) <= 1e-4, "Invalid ballot scores")
        return Ballot(order, tuple(scores))

    def votes(field):
        forward, reverse = record[field]
        menu = MENUS[robot]
        return parse(forward, menu), parse(reverse, menu[::-1])

    return Observation(robot, ratio, gap, offset, votes("with_jepa"), votes("without_jepa"))


def plan(records, choose):
    """Never pass a case ID, a condition, a result or another policy's action to choose."""
    decisions = {}
    for key, obs in records.items():
        pick = choose(obs)
        menu = MENUS[obs.robot]
        if type(pick) is not str or pick not in menu:
            raise ValueError(f"choose(obs) returned {pick!r} for {key}. Choose from {', '.join(menu)}.")
        decisions[key] = {**references(obs), "mine": pick}
    return decisions


def validate_outcomes(records, outcomes):
    require(set(records) == set(outcomes), "Missing or extra case")
    for key, obs in records.items():
        paths = outcomes[key]
        require(set(paths) == set(MENUS[obs.robot]), f"Missing or unexpected action in {key}")
        for values in paths.values():
            require(set(values) == {"ok", "end_frame"} and type(values["ok"]) is bool
                    and type(values["end_frame"]) is int
                    and values["end_frame"] > (546 if obs.robot == "g1" else 72),
                    f"Invalid recorded outcome in {key}")


def paired(keys, method, decisions, outcomes):
    """Count changes and successes relative to mixed. Time only joint successes."""
    wins, losses, changed, savings, successful = [], [], [], [], []
    for key in keys:
        row = decisions[key]
        action, baseline = row[method], row["mixed"]
        a, b = outcomes[key][action], outcomes[key][baseline]
        if action != baseline:
            changed.append(key)
        if a["ok"]:
            successful.append(a["end_frame"])
        if a["ok"] and b["ok"]:
            savings.append(b["end_frame"] - a["end_frame"])
        elif a["ok"]:
            wins.append(key)
        elif b["ok"]:
            losses.append(key)

    def seconds(frames):
        return sum(frames) / (len(frames) * HZ) if frames else None

    return {
        "n": len(keys), "successes": len(successful), "changed": changed,
        "wins": wins, "losses": losses, "both": len(savings),
        "mean_success_s": seconds(successful), "mean_saved_s": seconds(savings),
    }


def summarize(decisions, outcomes):
    return {
        group: {name: paired(keys, name, decisions, outcomes) for name in decisions[keys[0]]}
        for group, keys in GROUPS.items()
    }


def run(choose, case=None):
    inputs = read_data("inputs.json")
    require(set(inputs["cases"]) == set(IDS), "Expected 108 decision points")
    require(inputs["menus"] == {k: list(v) for k, v in MENUS.items()}, "Action order differs")
    records = {k: observation(inputs["cases"][k]) for k in IDS}
    for key, obs in records.items():
        require(obs.robot == ("g1" if key.startswith("g1-") else "panda"), f"Wrong robot in {key}")
    selected = {case: records[case]} if case is not None else records
    decisions = plan(selected, choose)

    results = read_data("outcomes.json")
    require(inputs["source_index_sha256"] == results["source_index_sha256"]
            and results["hz"] == HZ, "Mismatched recordings")
    outcomes = results["cases"]
    validate_outcomes(records, outcomes)
    return selected, decisions, {k: outcomes[k] for k in selected}
