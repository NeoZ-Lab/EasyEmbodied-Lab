"""Fit a two-order Fast-RUA decision rule and test it on a fresh balanced panel."""
import argparse
from pathlib import Path

from ..records import encode
from .plan import register


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="step", required=True)
    for cmd in ("register", "collect", "infer", "score", "verify"):
        p = sub.add_parser(cmd)
        p.add_argument("--out", required=True, type=Path)
        if cmd == "register":
            p.add_argument("--dev", required=True, type=Path, help="Verified 36-case Fast-RUA study")
        if cmd == "collect":
            p.add_argument("--workers", type=int, default=1, choices=range(1, 6))
        if cmd == "infer":
            p.add_argument("--model", required=True, type=Path)
        if cmd == "verify":
            p.add_argument("--dev", type=Path, help="Recompute calibration from the original panel")
            checks = p.add_mutually_exclusive_group()
            checks.add_argument("--physics", action="store_true")
            checks.add_argument("--model", type=Path)
    args = parser.parse_args(argv)
    if args.step == "register":
        result = register(args.out, args.dev)
    elif args.step == "collect":
        from .engine import collect
        result = collect(args.out, args.workers)
    elif args.step == "infer":
        from .engine import infer
        result = infer(args.out, args.model)
    else:
        from .report import report
        result = report(args.out, args.step == "verify")
        if args.step == "verify":
            from .audit import audit
            result.update(audit(args.out, args.dev, args.physics, args.model))
    print(encode(result))


if __name__ == "__main__":
    main()
