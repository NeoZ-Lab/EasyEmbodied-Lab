"""Local paired studies. No remote model or upload. Author ZZH."""
import argparse
from pathlib import Path

from .study import PLAN


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("cpu", "rua", "verify"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--fit", type=Path, required=True, help="Frozen intervention fit directory")
        cmd.add_argument("--out", type=Path, required=True, help="Study directory (new unless verifying)")
        if name != "verify":
            cmd.add_argument("--config", type=Path, default=PLAN)
        if name == "cpu":
            cmd.add_argument("--workers", type=int, default=1)
        elif name == "rua":
            cmd.add_argument("--python", type=Path, required=True, help="Local BF16 worker Python")
            cmd.add_argument("--model", type=Path, required=True, help="Local Fast-RUA directory")
    args = parser.parse_args(argv)
    if args.cmd == "cpu":
        from .cpu import run
    elif args.cmd == "rua":
        from .advisor import run
    else:
        from .verify import run
    run(args)


if __name__ == "__main__":
    main()
