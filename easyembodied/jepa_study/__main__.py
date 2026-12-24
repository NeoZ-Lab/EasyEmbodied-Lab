"""Offline Panda RGB study using an explicit local V-JEPA 2.1 target encoder."""
import argparse
from pathlib import Path

from .design import SPLITS, encode, register


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    sub = parser.add_subparsers(dest="step", required=True)
    sub.add_parser("register")
    capture = sub.add_parser("collect")
    capture.add_argument("split", choices=SPLITS)
    for step in (capture, sub.add_parser("replay")):
        step.add_argument("--workers", type=int, default=1)
    for name in ("fit", "predict"):
        step = sub.add_parser(name)
        step.add_argument("--source", type=Path, required=True)
        step.add_argument("--checkpoint", type=Path, required=True)
        step.add_argument("--batch", type=int, default=8)
    sub.add_parser("report")
    sub.add_parser("verify")
    args = parser.parse_args(argv)
    root = args.out
    if args.step == "register":
        result = register(root)
    elif args.step in ("collect", "replay"):
        from .collect import collect, replay
        result = collect(root, args.split, args.workers) if args.step == "collect" else replay(root, args.workers)
    elif args.step in ("fit", "predict"):
        from .probe import run
        result = run(root, args.step, args.source, args.checkpoint, args.batch)
    else:
        from .report import report
        result = report(root, verify=args.step == "verify")
    print(encode(result))


if __name__ == "__main__":
    main()
