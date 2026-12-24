"""Offline input diagnostic for a live SmolVLA checkpoint. Author ZZH."""
import argparse
import json
from pathlib import Path

from .protocol import plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("plan")
    for name in ("run", "smoke"):
        run = commands.add_parser(name, help="Launch via easyembodied/vla_inputs/run.sh")
        run.add_argument("out", type=Path)
        run.add_argument("--lab", type=Path, required=True)
    audit = commands.add_parser("audit")
    audit.add_argument("folder", type=Path)
    audit.add_argument("--reports", type=Path)
    args = parser.parse_args()
    if args.command == "plan":
        print(json.dumps(plan(), indent=2))
    elif args.command == "audit":
        from .audit import report
        report(args.folder, args.reports)
    else:
        from .runner import run
        run(args.out, args.lab, smoke=args.command == "smoke")


if __name__ == "__main__":
    main()
