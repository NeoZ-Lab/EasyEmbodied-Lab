"""Preregister, collect, infer, score and verify matched Fast-RUA inputs."""
import argparse
from pathlib import Path

from ..records import encode
from .study import collect, register


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="step", required=True)
    for cmd in ("register", "collect", "infer", "score", "verify", "case", "lesson"):
        p = sub.add_parser(cmd)
        p.add_argument("--out", required=True, type=Path, help="Study directory")
        if cmd == "register":
            p.add_argument("--layouts", type=int, default=12, help="Number of layouts starting from 8000")
        if cmd == "collect":
            p.add_argument("--workers", type=int, default=1, choices=range(1, 6))
        if cmd == "infer":
            p.add_argument("--model", required=True, type=Path, help="Local Fast-RUA checkpoint directory")
        if cmd == "verify":
            checks = p.add_mutually_exclusive_group()
            checks.add_argument("--model", type=Path, help="Also hash the checkpoint and re-render each prompt on CPU")
            checks.add_argument("--physics", action="store_true", help="Also repeat both native Panda branches")
        if cmd == "lesson":
            p.add_argument("--html", required=True, type=Path, help="Fresh output HTML file")
            p.add_argument("--lang", choices=("en", "zh"), default="en")
        if cmd == "case":
            p.add_argument("--index", type=int, default=1, help="1-based index in the study")
            p.add_argument("--reveal", action="store_true", help="Reveal choices and outcomes")
    args = parser.parse_args(argv)
    root = args.out
    if args.step == "register":
        result = register(root, args.layouts)
    elif args.step == "collect":
        result = collect(root, args.workers)
    elif args.step == "infer":
        from .inference import infer
        result = infer(root, args.model)
    elif args.step == "lesson":
        from .lesson import export
        result = export(root, args.html, args.lang)
    else:
        from .report import case, report
        if args.step == "case":
            result = case(root, args.index, args.reveal)
        else:
            result = report(root, verify=args.step == "verify")
            if args.step == "verify" and args.model is not None:
                from .audit import audit
                result["audit"] = audit(root, args.model)
            if args.step == "verify" and args.physics:
                from .audit import audit_physics
                result["physics"] = audit_physics(root)
    print(encode(result))


if __name__ == "__main__":
    main()
