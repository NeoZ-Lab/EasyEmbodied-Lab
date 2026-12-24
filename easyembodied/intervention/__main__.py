"""Offline tooling for a single, grouped Panda experiment."""
import argparse
from pathlib import Path

from .study import PLAN, SPLITS


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m easyembodied.intervention")
    commands = parser.add_subparsers(dest="command", required=True)
    plan = commands.add_parser("register", help="Freeze layout groups and utility before collection")
    plan.add_argument("--config", type=Path, default=PLAN)
    data = commands.add_parser("collect", help="Simulate paired outcomes in the Panda environment")
    data.add_argument("split", choices=SPLITS)
    data.add_argument("--workers", type=int, default=1)
    fit = commands.add_parser("fit", help="Train only on training rows and select by validation utility")
    fit.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    report = commands.add_parser("report", help="Verify the completed panel and write paired statistics")
    for sub in (plan, data, fit, report):
        sub.add_argument("--root", type=Path, required=True)
    args = parser.parse_args(argv)
    root = args.root
    if args.command == "register":
        from .study import register
        print(register(root, args.config)["plan"])
    elif args.command == "collect":
        from .collect import collect
        print(collect(root, args.split, args.workers)["sha256"])
    elif args.command == "fit":
        from .train import train
        train(root, args.device)
    else:
        from .evaluation import report
        report(root)


if __name__ == "__main__":
    main()
