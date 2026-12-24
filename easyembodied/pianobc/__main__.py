"""Reproducible G1 piano imitation learning with separate CPU and learning environments."""
import argparse
from pathlib import Path

from .collection import collect


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="stage", required=True)
    for stage in ("collect", "prepare", "fit", "relabel", "postfit", "evaluate", "report"):
        p = commands.add_parser(stage)
        p.add_argument("--out", type=Path, required=True, help="New output directory")
        if stage in ("collect", "evaluate", "relabel"):
            p.add_argument("--workers", type=int, default=1, help="CPU physics workers")
        if stage != "collect":
            p.add_argument("--source", type=Path, required=True)
        if stage == "fit":
            p.add_argument("--group", choices=("compact", "act", "all"), default="all")
            p.add_argument("--device", choices=("cuda", "cpu"), default="cpu")
        if stage in ("relabel", "postfit"):
            p.add_argument("--base", type=Path, required=True)
        if stage == "postfit":
            p.add_argument("--feedback", type=Path, required=True)
            p.add_argument("--device", choices=("cuda", "cpu"), default="cpu")
        if stage == "report":
            p.add_argument("--reference", type=Path, help="Original expert runs for parity checks")
            p.add_argument("--validation", type=Path, help="Validation folder for a frozen test comparison")
        if stage == "evaluate":
            p.add_argument("--models", type=Path, nargs="+", required=True)
            p.add_argument("--split", choices=("validation", "test"), default="validation")
    args = parser.parse_args(argv)
    if args.stage == "collect":
        collect(args.out, args.workers)
    elif args.stage == "prepare":
        from .prepare import prepare
        prepare(args.source, args.out)
    elif args.stage == "fit":
        from .fit import fit
        fit(args.source, args.out, args.device, args.group)
    elif args.stage == "relabel":
        from .feedback import relabel
        relabel(args.source, args.base, args.out, args.workers)
    elif args.stage == "postfit":
        from .postfit import postfit
        postfit(args.source, args.base, args.feedback, args.out, args.device)
    elif args.stage == "evaluate":
        from .evaluate import evaluate
        evaluate(args.source, args.models, args.out, args.split, args.workers)
    else:
        from .report import report
        report(args.source, args.out, args.reference, args.validation)


if __name__ == "__main__":
    main()
