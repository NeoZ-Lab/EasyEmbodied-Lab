"""Assemble the recorded visual-monitor lesson from numeric, shareable measurements."""
from __future__ import annotations

import argparse
import base64
import csv
import json
from math import isclose
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "vla_lab" / "monitor"
OUT = FOLDER.with_suffix(".html")


def check(condition, message):
    if not condition:
        raise ValueError(message)


def validate(trace, row, limit):
    """Check the measurement clock, displayed decisions, tool names and aggregate CSV."""
    identity = int(row["seed"]), row["condition"]
    check((trace["seed"], trace["condition"]) == identity, "Mismatched pair")
    points, votes = trace["checks"], trace["votes"]
    # The terminal observation does not issue another policy command.
    end = int(row["decision_step"]) if row["decision_step"] else int(row["adaptive_steps"]) - 1
    check([p["step"] for p in points] == list(range(35, end + 1, 5)), "Missing visual check")
    previous = set()
    for point in points:
        check(point["issued"] + 31 == point["due"] == point["step"] - 4, "Invalid prediction time")
        patches = base64.b64decode(point["patches"], validate=True)
        check(len(patches) == 24 * 24, "Invalid error grid")
        # A display cell is rounded to uint8. Check p90 against the same percentile
        # of the grid within that quantization error. Never route using the grid.
        values = sorted(patches)
        quantile = (values[517] + values[518]) / 255
        check(abs(quantile - point["p90"]) <= 1 / 255 + 1e-8, "Patch data and percentile differ")
        ratios = point["ratios"]
        check(set(ratios) == {"e31", "p90", "e5", "motion", "grip"}, "Incomplete monitor")
        check(isclose(point["p90"] / limit, ratios["p90"]), "Wrong threshold")
        alerts = {name for name, ratio in ratios.items() if ratio > 1}
        # Only the repeated p90 rule fires on this cohort. Guard against using
        # that simplified explanation on recordings with another cause.
        families = ({"p90", "e31"}, {"e5"}, {"motion", "grip"})
        check(max(ratios.values()) < 1.65 and sum(bool(a & alerts) for a in families) <= 1
              and not (alerts & families[0] and max(ratios.values()) >= 1.10), "Unexpected trigger")
        repeated = alerts & previous
        check(not repeated or repeated == {"p90"}, "Another signal triggered")
        check(point["route"] == ("R" if repeated else "C"), "Decision disagrees with signals")
        check((point["route"] == "R") == (str(point["step"]) == row["decision_step"]),
              "Wrong decision step")
        previous = alerts

    check(len(votes) == int(row["rua_calls"]), "Call count mismatch")
    if not votes:
        check(not row["decision_step"], "Missing menu")
        return
    check(len(votes) == 2, "Expected two menu orders")
    for point, key in zip(points[-2:], ("p90_previous_ratio", "p90_ratio")):
        check(f"{point['ratios']['p90']:.4f}" == row[key], "Percentile mismatch")
    menus = []
    for order, choices in zip(("forward", "reverse"), votes):
        tools = [x["tool"] for x in choices]
        menus.append(tools)
        check(len(tools) == len(set(tools)) and set(tools) <= {"inspect", "move", "handback"},
              "Unknown tool")
        check([x["letter"] for x in choices] == list("ABC"[:len(tools)]), "Menu labels differ")
        check(all(0 <= x["score"] <= 1 for x in choices)
              and isclose(sum(x["score"] for x in choices), 1, abs_tol=1e-6), "Invalid scores")
        chosen = max(choices, key=lambda item: item["score"])
        check(chosen["tool"] == row[order + "_tool"]
              and f"{chosen['score']:.4f}" == row[order + "_score"], "Vote mismatch")
    check(menus[0] == menus[1][::-1], "Menu is not reversed")


def read():
    data = json.loads((FOLDER / "measurements.json").read_bytes())
    with (ROOT / "docs/libero-task5.csv").open(newline="", encoding="utf-8") as src:
        rows = list(csv.DictReader(src))
    check(len(data["traces"]) == len(rows) == 9, "Expected nine pairs")
    for trace, row in zip(data["traces"], rows):
        validate(trace, row, data["p90Limit"])
        trace["pair"] = row
    return data


def build():
    body = (FOLDER / "template.html").read_text(encoding="utf-8")
    icon = (ROOT / "playground/static/emblem.svg").read_bytes()
    packet = json.dumps(read(), separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    return (body.replace("{{ICON}}", "data:image/svg+xml;base64," + base64.b64encode(icon).decode())
            .replace("{{CSS}}", (FOLDER / "page.css").read_text(encoding="utf-8"))
            .replace("{{JS}}", (FOLDER / "page.js").read_text(encoding="utf-8"))
            .replace("{{DATA}}", packet).encode("utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    data = build()
    if args.check:
        if not OUT.is_file() or OUT.read_bytes() != data:
            parser.error("Run python tools/build_monitor.py to rebuild vla_lab/monitor.html")
    else:
        OUT.write_bytes(data)
    print("Visual monitor · 9 pairs · 3 requests · 6 votes")


if __name__ == "__main__":
    main()
