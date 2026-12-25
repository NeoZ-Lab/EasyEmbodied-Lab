"""Build or audit the offline clips without loading a simulator or calling a model."""
from __future__ import annotations

import argparse
import base64
import gzip
import json
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from easyembodied.games.courses import CLASSIC, COURSES, HARD
from easyembodied.games.report import WEB, collection, page, summary, verify

CLIPS = WEB / "clips.js"
LEAGUE = WEB / "league.js"
ADVANCED = WEB / "hard.js"


def read(path=CLIPS):
    encoded = path.read_text(encoding="utf-8").split("=", 1)[1].strip().removesuffix(";")
    return [json.loads(gzip.decompress(base64.b64decode(item, validate=True))) for item in json.loads(encoded)]


def publish(r):
    """Keep observations, outcomes, timings and sampled poses. Drop gateway token accounting."""
    for row in r["decisions"]:
        row.pop("usage", None)
    for frame in r["frames"]:
        for pose in frame[2:]:
            pose[:] = [round(q, 4) for q in pose]
    return r


def audit(records, courses=CLASSIC):
    if [r["course"]["key"] for r in records] != list(courses):
        raise ValueError("Provide one completed recording per course in catalogue order")
    for r in records:
        verify(r)
        if r["robot"] not in COURSES[r["course"]["key"]].robots or not r.get("rig"):
            raise ValueError("Missing or incompatible recording rig")
        print(r["course"]["key"], len(r["names"]), "racers", summary(r)["status"])


def simulate(r):
    """Re-execute the recorded tool calls offline, checking every observation and contact."""
    from playground.race.match import Match

    key = r["course"]["key"]
    match = Match(COURSES[key], r["names"], r["seed"], robot=r["robot"])
    while not match.done:
        views = match.views()
        rows = [row for row in r["decisions"] if row["tick"] == match.tick]
        if {row["lane"]: row["view"] for row in rows} != views:
            raise ValueError(f"{key}: changed observations at {match.tick} ms")
        votes = {row["lane"]: {k: row[k] for k in ("pick", "status")} for row in rows}
        match.advance(views, votes)
    replay = publish(match.packet())
    for field in ["events", "results", "frames"]:
        if replay[field] != r[field]:
            raise ValueError(f"{key}: changed {field}")
    if "line" in r and replay["line"] != r["line"]:
        raise ValueError(f"{key}: changed high-rate finish samples")
    print(key, "matched", len(replay["frames"]), "frames", flush=True)
    return replay["line"]


def rearrange(record, order):
    """Play the same skills in a different lane order, without requesting new decisions."""
    from easyembodied.games.skills import menu
    from playground.race.match import Match

    racers = [record["names"][lane] for lane in order]
    game = Match(COURSES[record["course"]["key"]], racers, record["seed"],
                 record=False, robot=record["robot"])
    while not game.done:
        choices = {d["lane"]: d for d in record["decisions"] if d["tick"] == game.tick}
        views = game.views()
        votes = {}
        for lane, obs in views.items():
            previous = choices.get(order[lane])
            commands = [s.label() for s in menu(obs)]
            if previous is None or previous["command"] not in commands:
                # Do not supply an invented action if physics diverges across checkpoints.
                return dict(incompatible_ms=game.tick, lane=order[lane])
            votes[lane] = dict(status=previous["status"], pick=commands.index(previous["command"]))
        game.advance(views, votes)
    results = game.result()
    return dict(order=order, ticks=[results[order.index(i)]["tick"] for i in range(len(order))])


def check_lanes(heat):
    field = list(range(len(heat["names"])))
    first = sorted((r["tick"], r["lane"]) for r in heat["results"] if r["tick"] is not None)
    checks = {"reverse": rearrange(heat, field[::-1])}
    if len(first) > 1:
        i, j = first[0][1], first[1][1]
        field[i], field[j] = j, i
        checks["pair"] = rearrange(heat, field)
    print(heat["course"]["key"], checks, flush=True)
    return checks


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("records", nargs="*", type=Path, help="Omit to audit the existing clips")
    cli.add_argument("--simulate", action="store_true", help="Also re-run physics with recorded choices")
    cli.add_argument("--finish-samples", action="store_true",
                     help="Re-simulate, verify the old recording and add physics-rate finish measurements")
    cli.add_argument("--review-lanes", action="store_true",
                     help="Reapply commands with the top two swapped and all lanes reversed")
    selection = cli.add_mutually_exclusive_group()
    selection.add_argument("--hard", action="store_true", help="Build or check the five harder tracks")
    selection.add_argument("--league", action="store_true", help="Build or check the ten-model league")
    cli.add_argument("--export", type=Path, help="Save all three collections in a self-contained offline HTML file")
    args = cli.parse_args()
    path = ADVANCED if args.hard else LEAGUE if args.league else CLIPS
    if args.records:
        heats = [publish(json.loads(p.read_bytes())) for p in args.records]
        audit(heats, HARD if args.hard else CLASSIC)
    else:
        heats = read(path)
        audit(heats, HARD if args.hard else CLASSIC)
    if args.simulate or args.finish_samples:
        for heat in heats:
            line = simulate(heat)
            if args.finish_samples:
                heat.update(line=line, line_source="resimulated")
    if args.review_lanes:
        for heat in heats:
            heat["lane_checks"] = check_lanes(heat)
    if args.records or args.finish_samples or args.review_lanes:
        path.write_text(collection(heats, league=args.league, hard=args.hard), encoding="utf-8")
    if args.export:
        html = page(read(), read(LEAGUE), read(ADVANCED))
        with args.export.open("x", encoding="utf-8") as target:
            target.write(html)
