"""Command-line entry point for the paired LIBERO study. Author ZZH."""
import argparse
import json
from pathlib import Path

from .protocol import plan


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    commands.add_parser("plan", help="Print the fixed design before evaluation")
    for name in ("smoke", "run"):
        run = commands.add_parser(name, help="Launch via tools/vla_study.sh")
        run.add_argument("out", type=Path)
        run.add_argument("--lab", type=Path, required=True)
    audit = commands.add_parser("audit", help="Check a completed run without any ML packages")
    audit.add_argument("folder", type=Path)
    audit.add_argument("--reports", type=Path, help="Write new summary.json and card.json here")
    args = cli.parse_args()
    if args.command == "plan":
        print(json.dumps(plan(), indent=2, ensure_ascii=False))
    elif args.command == "audit":
        from .audit import report
        report(args.folder, args.reports)
    else:
        from .runner import run
        run(args.lab, args.out, smoke=args.command == "smoke")


if __name__ == "__main__":
    main()
