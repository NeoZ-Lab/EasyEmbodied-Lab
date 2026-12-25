"""Small, portable race replays and championship standings. Author ZZH."""
from __future__ import annotations

import base64
from collections import Counter
import gzip
import json
from pathlib import Path

from paths import CODE

WEB = CODE / "demo/games"
SCRIPTS = ("renderer", "geometry", "robots", "labels", "obstacles", "coast", "stadium", "words", "arena")


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def standings(records):
    """One point per opponent beaten, half for a tie. Non-finishers score zero."""
    rows = {}
    for record in records:
        results = record["results"]
        for name, result in zip(record["names"], results):
            item = rows.setdefault(name, dict(name=name, points=0., wins=0, finishes=0, races=0))
            item["races"] += 1
            if result["rank"] is not None:
                item["wins"] += int(result["rank"] == 1)
                item["finishes"] += 1
                item["points"] += sum((.5 if other["tick"] == result["tick"] else
                                       float(other["tick"] is None or other["tick"] > result["tick"]))
                                      for other in results if other["lane"] != result["lane"])
    return sorted(rows.values(), key=lambda x: (-x["points"], -x["finishes"], -x["wins"]))


def summary(record):
    ballots = record["decisions"]
    return dict(course=record["course"]["key"], robot=record["robot"], seed=record["seed"],
                names=record["names"], results=record["results"],
                status=dict(Counter(d["status"] for d in ballots)),
                api_tokens=sum(d.get("usage", {}).get("total_tokens", 0) for d in ballots))


def verify(record):
    """Cross-check timing, adjudication and delivered choices before making a clip."""
    if record["format"] != "easyembodied.race.v1":
        raise ValueError("Unknown recording")
    if record.get("robot") not in ("go2", "g1") or record.get("step_ms") != (5 if record["robot"] == "go2" else 2):
        raise ValueError("Unexpected robot or physics step")
    times = [f[0] for f in record["frames"]]
    if times != sorted(set(times)) or times[0] != 0 or times[-1] != record["tick"]:
        raise ValueError("Frame timeline mismatch")
    if len(record["names"]) != len(record["results"]):
        raise ValueError("Incomplete field")
    for i, result in enumerate(record["results"]):
        finish = [e["tick"] for e in record["events"] if e["kind"] == "finish" and e["lane"] == i]
        tick = result["tick"]
        rank = None if tick is None else 1 + sum(
            r["tick"] is not None and r["tick"] < tick for r in record["results"])
        if result["lane"] != i or finish != ([] if tick is None else [tick]) or result["rank"] != rank:
            raise ValueError("Finish mismatch")
        if record.get("line") and tick is not None:
            crossing = next((f[0] for f in record["line"] if f[i+1] >= 0), None)
            if crossing != tick:
                raise ValueError("Measured torso crossing differs from finish tick")
        steps = [d for d in record["decisions"] if d["lane"] == i]
        if [d["tick"] for d in steps] != list(range(0, tick or record["limit"], record["round_ticks"])):
            raise ValueError("Missing decision")
        for d in steps:
            expected = d["menu"][d["pick"]] if d["status"] == "ok" else "hold"
            if d["command"] != expected:
                raise ValueError("Command mismatch")


def pack(record):
    verify(record)
    data = gzip.compress(encode(record).encode(), compresslevel=7, mtime=0)
    return base64.b64encode(data).decode("ascii")


def collection(records, league=False, hard=False):
    target = "window.RACE_HARD=" if hard else "window.RACE_LEAGUE=" if league else "window.RACE_CLIPS="
    return target + encode([pack(r) for r in records]) + ";\n"


def page(records, league=(), hard=()):
    """Inline all dependencies for file:// playback. Only base64 crosses into a script."""
    html = (WEB / "index.html").read_text(encoding="utf-8")
    cup = f"<script>{collection(league, league=True)}</script>" if league else ""
    html = html.replace('<script src="league.js"></script>', cup)
    advanced = f"<script>{collection(hard, hard=True)}</script>" if hard else ""
    html = html.replace('<script src="hard.js"></script>', advanced)
    css = (WEB / "arena.css").read_text(encoding="utf-8")
    html = html.replace('<link rel="stylesheet" href="arena.css">', f"<style>{css}</style>")
    for key in ("clips", *SCRIPTS):
        script = collection(records) if key == "clips" else (WEB / f"{key}.js").read_text(encoding="utf-8")
        html = html.replace(f'<script src="{key}.js"></script>', f"<script>{script}</script>")
    return html


def write(path: Path, record):
    verify(record)
    path.write_text(encode(record) + "\n", encoding="utf-8")
