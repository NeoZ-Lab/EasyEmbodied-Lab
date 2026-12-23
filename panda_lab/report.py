"""Turn measured poses into a portable report, without a web server or robot files."""
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ACTIONS = ("reuse", "inspect")


def validate(report):
    if report.get("schema") != 1 or not 1 <= len(report["cases"]) <= 9:
        raise ValueError("Expected one to nine paired experiments")
    for case in report["cases"]:
        history = case["history"]
        if len(history) != 19 or not math.isclose(max(history), case["peak"]):
            raise ValueError("Prediction peak disagrees with observation history")
        if case["matched"] != ("votes" in case):
            raise ValueError("Inconsistent cached votes")
        paths = [case["paths"][a] for a in ACTIONS]
        if paths[0]["frames"][0] != paths[1]["frames"][0]:
            raise ValueError("Both continuations must start at the same measured pose")
        for path in paths:
            if path["start"] != case["start"] or len(path["frames"]) != path["end"] - case["frame"] + 1:
                raise ValueError("Start or duration differs from measured branch")
            if any(s["f"] != case["frame"] + i or len(s["pose"]) != 28
                   for i, s in enumerate(path["frames"])):
                raise ValueError("Expected four consecutive rigid-body poses per frame")


def render(report):
    validate(report)
    page = (HERE / "viewer" / "template.html").read_text(encoding="utf-8")
    files = {
        "LOGO": ROOT / "playground/static/emblem.svg",
        "STYLE": HERE / "viewer" / "style.css",
        "DRAW": ROOT / "demo/src/drawing.js",
        "VIEW": HERE / "viewer" / "viewer.js",
    }
    for name, source in files.items():
        page = page.replace("{{" + name + "}}", source.read_text(encoding="utf-8").strip())
    # HTML parsing treats a literal closing tag as markup even for application/json.
    data = json.dumps(report, allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")
    return page.replace("{{REPORT}}", data)
