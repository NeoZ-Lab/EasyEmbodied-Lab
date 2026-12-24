"""Train an optional sparse PPO gate for G1. Author ZZH."""
from __future__ import annotations

import argparse
from pathlib import Path

from .design import register


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="cmd", required=True)
    for stage in ("register", "fit", "evaluate", "verify"):
        p = commands.add_parser(stage)
        p.add_argument("--base", required=True, type=Path, help="Piano BC root with runs and compact")
        p.add_argument("--out", required=True, type=Path, help="Separate PPO study directory")
        if stage in ("register", "evaluate", "verify"):
            p.add_argument("--workers", type=int, default=8)
        if stage == "register":
            p.add_argument("--updates", type=int, default=12)
            p.add_argument("--smoke", action="store_true")
        if stage == "verify":
            p.add_argument("--physics", action="store_true", help="Repeat all scorer runs in MuJoCo")
        if stage == "fit":
            p.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    args = parser.parse_args(argv)
    if args.cmd == "register":
        register(args.base, args.out, args.workers, args.updates, args.smoke)
    elif args.cmd == "fit":
        from .train import fit
        fit(args.base, args.out, args.device)
    elif args.cmd == "evaluate":
        from .evaluate import evaluate
        evaluate(args.base, args.out, args.workers)
    else:
        from .evaluate import verify_study
        verify_study(args.base, args.out, args.workers, args.physics)


if __name__ == "__main__":
    main()
