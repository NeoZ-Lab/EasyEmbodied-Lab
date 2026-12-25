"""Race models in EasyEmbodied Lab. Use ./studio games serve to play in a browser."""
from __future__ import annotations

import argparse
from datetime import datetime
import json
from pathlib import Path

from paths import DATA
from .courses import COURSES, MAX_LANES, SERIES
from .players import Field, Gateway, catalog, probe
from .report import encode, page, standings, summary, write
from .skills import BOTS


def run(args):
    from playground.race.match import Match

    gateway = Gateway(args.timeout) if args.online else None
    models = catalog(gateway) if gateway else []
    names = models if args.players == "all" else [n.strip() for n in args.players.split(",")]
    if not 2 <= len(names) <= MAX_LANES or len(set(names)) != len(names):
        raise ValueError(f"Choose 2 to {MAX_LANES} distinct players")
    if set(names) - set(BOTS) - set(models):
        raise ValueError("Unknown player. Use --online for API racers and 'models' to see the catalogue.")
    courses = list(SERIES[args.course].values()) if args.course in SERIES else [COURSES[args.course]]
    if args.robot and any(args.robot not in c.robots for c in courses):
        raise ValueError("Hand courses require G1")
    out = args.out or DATA / "games" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    out.mkdir(parents=True, exist_ok=False)
    records = []
    for course in courses:
        for players in ([names, names[::-1]] if args.swap else [names]):
            match = Match(course, players, args.seed, robot=args.robot)
            print(f"{course.zh} · {course.en} · {match.world.robot} · {', '.join(players)}", flush=True)
            with Field(players, gateway, args.timeout) as field:
                record = match.run(field, progress if gateway else None)
            records.append(record)
            write(out / f"{len(records):02}-{course.key}.json", record)
            print(encode(summary(record)), flush=True)
    table = standings(records)
    (out / "standings.json").write_text(encode(table) + "\n", encoding="utf-8")
    (out / "index.html").write_text(page(records), encoding="utf-8")
    print(encode(table))
    print((out / "index.html").resolve())


def progress(match):
    print(f"{match.tick/1000:6.2f}s  " + "  ".join(
        f"{match.names[r.lane]} {r.pose[0]:.2f}m {r.row['command']} ({r.row['status']})"
        for r in match.robots), flush=True)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__, epilog="First install: ./studio games setup [--from-dir DEPS]")
    ops = cli.add_subparsers(dest="command", required=True)
    ops.add_parser("courses", help="List courses, mechanisms and supported robots")
    models = ops.add_parser("models", help="Query the configured API for candidate chat models")
    models.add_argument("--probe", action="store_true", help="Ask each model one short test question")
    serve = ops.add_parser("serve", help="Open a loopback-only game server")
    serve.add_argument("--port", type=int, default=7880)
    race = ops.add_parser("race", help="Run a heat, a five-course cup or all ten courses")
    race.add_argument("--players", default="pilot,scout,rival,surfer",
                      help="Comma-separated local bot names or API IDs. 'all' uses the online catalogue")
    race.add_argument("--course", choices=[*COURSES, *SERIES], default="surf")
    race.add_argument("--robot", choices=("go2", "g1"), help="Default Go2 on open courses, G1 on hand courses")
    race.add_argument("--seed", type=int, default=3)
    race.add_argument("--swap", action="store_true", help="Repeat each heat with lanes reversed")
    race.add_argument("--out", type=Path, help="New directory for race JSON, standings and offline viewer")
    for parser in (race, serve):
        parser.add_argument("--online", action="store_true", help="Allow model API calls for selected racers")
    for parser in (race, serve, models):
        parser.add_argument("--timeout", type=float, default=45., help="Common decision deadline in wall seconds")
    replay = ops.add_parser("replay", help="Package existing race JSON as an offline viewer")
    replay.add_argument("records", nargs="+", type=Path)
    replay.add_argument("--out", type=Path, required=True)
    args = cli.parse_args(argv)
    try:
        if args.command == "models":
            g = Gateway(args.timeout)
            names = catalog(g)
            print(encode(probe(g, names) if args.probe else names))
        elif args.command == "courses":
            for c in COURSES.values():
                print(c.key, c.zh, c.en, "/".join(c.robots), "→".join(s.kind for s in c.stages))
            print("Local racers:", ", ".join(BOTS))
        elif args.command == "replay":
            records = [json.loads(f.read_bytes()) for f in args.records]
            html = page(records)
            with args.out.open("x", encoding="utf-8") as stream:
                stream.write(html)
            print(args.out.resolve())
        elif args.command == "serve":
            import uvicorn
            from .server import application
            app = application(args.online, args.timeout)
            print(f"EasyEmbodied Lab · http://127.0.0.1:{args.port}/games/", flush=True)
            uvicorn.run(app, host="127.0.0.1", port=args.port, access_log=False)
        else:
            run(args)
    except (OSError, ValueError, ImportError, RuntimeError) as error:
        cli.error(str(error))


if __name__ == "__main__":
    main()
