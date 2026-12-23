"""Run from the repository root with python -m panda_lab."""
import argparse
import json
from pathlib import Path
import sys

from . import assets


def fetch(args):
    parser = argparse.ArgumentParser(prog="python -m panda_lab fetch",
                                     description="Install the pinned Panda model. Existing files are verified in place.")
    parser.add_argument("--from-dir", type=Path, metavar="DIR",
                        help="Import a directory with panda.xml, LICENSE and assets/ without network access.")
    source = parser.parse_args(args).from_dir
    try:
        target = assets.install(source.expanduser() if source else None)
    except (OSError, ValueError) as exc:
        parser.error(f"{exc}\nCheck your network or use fetch --from-dir DIR. "
                     "Choose a fresh EMBODIED_DATA directory if an existing copy differs.")
    print(f"Verified {len(assets.manifest())} files at {target}\nMuJoCo Menagerie {assets.REVISION}")
    return 0


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args[:1] == ["fetch"]:
        return fetch(args[1:])
    parser = argparse.ArgumentParser(
        prog="python -m panda_lab", description="Run two CPU MuJoCo branches from one Panda decision.",
        epilog="Install assets first with python -m panda_lab fetch [--from-dir DIR].")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--case", default="shift-1", help="normal-N or shift-N, N in 0–7 or 440–455")
    group.add_argument("--all", action="store_true", help="Run all 48 decisions and 96 branches.")
    parser.add_argument("--workers", type=int, default=1, metavar="N", help="1–8 CPU processes for --all.")
    parser.add_argument("--strict", action="store_true", help="Also require exact archived hashes.")
    parser.add_argument("--json", action="store_true", help="Print a machine-readable report.")
    options = parser.parse_args(args)
    if not 1 <= options.workers <= 8:
        parser.error("--workers must be between 1 and 8")
    keys = [f"{kind}-{seed}" for seed in (*range(8), *range(440, 456)) for kind in ("normal", "shift")]
    if not options.all and options.case not in keys:
        parser.error("unknown case, use normal-N or shift-N with N in 0–7 or 440–455")
    try:
        assets.verify(assets.directory())
    except (OSError, ValueError) as exc:
        parser.error(f"{exc}\nRun python -m panda_lab fetch or python -m panda_lab fetch --from-dir DIR")
    from .runtime import warn
    warn()
    try:
        from .experiment import run, display
    except ImportError as exc:
        parser.error(f"{exc}\nRun python -m pip install -r panda_lab/requirements.txt")
    try:
        report = run(keys if options.all else [options.case], options.workers, options.strict)
    except (RuntimeError, ValueError, OSError, FloatingPointError) as exc:
        parser.error(f"{exc}\nSee panda_lab/README.md for environment and verification checks.")
    print(json.dumps(report, indent=2, allow_nan=False) if options.json else display(report))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
