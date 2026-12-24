"""Paired planner study. Remote requests require explicit opt-in. Author ZZH."""
from __future__ import annotations
import argparse
from pathlib import Path

from ..config import EXAMPLES, read_config as read, require
from ..intervention.study import write
from . import remote

PLAN = EXAMPLES / "amma-planning.json"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("probe", "plan", "transfer", "live", "verify"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--cpu", type=Path)
    parser.add_argument("--fit", type=Path)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--config", type=Path, default=PLAN)
    parser.add_argument("--allow-api", action="store_true")
    args = parser.parse_args(argv)
    cfg = read(args.config)
    require(args.allow_api == (args.stage in ("probe", "plan", "live")), "Use --allow-api for network stages only")
    require(1 <= args.workers <= 32, "Invalid number of workers")
    require(type(cfg["max_tokens"]) is int and 1 <= cfg["max_tokens"] <= 256, "Invalid token budget")
    if args.stage == "probe":
        args.out.mkdir(exist_ok=False, parents=True)
        write(args.out / "spec.json", cfg)
        write(args.out / "probe.json", remote.probe(cfg))
    else:
        require(cfg == read(args.out / "spec.json"), "Planning protocol changed")
        from . import plans
        getattr(plans, args.stage)(args, cfg)


if __name__ == "__main__":
    main()
