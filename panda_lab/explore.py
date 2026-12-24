"""Compare two real Panda rollouts after varying a tray force, without looking up outcomes."""
import argparse
import json
import math
from pathlib import Path
import sys

from . import assets

DEFAULT_SEED = 19
DEFAULT_FORCES = (0.0, 0.5, 1.06)
BODIES = ("cup", "hand", "door_block", "tray")


def validate(seed, forces):
    if type(seed) is not int or not 0 <= seed <= 99999:
        raise ValueError("--seed must be an integer from 0 to 99999")
    if not 1 <= len(forces) <= 9:
        raise ValueError("--forces requires 1 to 9 values")
    if any(type(f) not in (int, float) or not (0 <= f <= 1.5 and math.isfinite(f)) for f in forces):
        raise ValueError("Each tray force must be finite and between 0 and 1.5 N")


def tray_world(magnitude, *, base=None):
    """Keep the simulator's direction and pulse schedule, changing only its strength."""
    from playground.arm import Manipulate

    class TrayExperiment(base or Manipulate):
        def forces(self):
            super().forces()
            applied = self.d.qfrc_applied
            dof = self.m.joint("tray_y").dofadr[0]
            # The original hook decrements the pulse counter *after* applying a force.
            # Read the force itself to preserve its last active tick.
            if applied[dof] != 0.0:
                applied[dof] = math.copysign(magnitude, applied[dof])

    return TrayExperiment


def capture(world):
    """Measured world-space poses in drawing.js order, with MuJoCo wxyz quaternions."""
    pose = []
    for name in BODIES:
        body = world.d.body(name)
        pose.extend(round(float(v), 6) for v in body.xpos)
        pose.extend(round(float(v), 6) for v in body.xquat)
    return dict(f=world.frame, gap=round(world.robot.width, 6), pose=pose)


def explore(seed=DEFAULT_SEED, forces=DEFAULT_FORCES):
    validate(seed, forces)
    try:
        assets.verify(assets.directory())
    except (ValueError, OSError) as exc:
        raise ValueError(f"{exc}\nRun python -m panda_lab fetch or import the pinned model with fetch --from-dir DIR") from exc
    from .runtime import warn
    environment = warn()
    from .experiment import branch, configure, cup_policy, fork
    previous = configure()
    try:
        cases = []
        for magnitude in forces:
            challenge = "shift" if magnitude else "normal"
            origin, row = fork(f"{challenge}-{seed}", world_factory=tray_world(magnitude),
                               include_history=True)
            row["force"] = float(magnitude)
            row["paths"] = {action: branch(origin, action, capture=capture) for action in cup_policy.ACTIONS}
            cases.append(row)
        return dict(schema=1, seed=seed, runtime=environment, cases=cases)
    finally:
        configure(previous)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m panda_lab.explore", description=__doc__)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help="Initial state from 0 to 99999 (default 19).")
    parser.add_argument("--forces", type=float, nargs="+", default=DEFAULT_FORCES, metavar="N",
                        help="One to nine tray forces, each 0 to 1.5 N (default 0 0.5 1.06).")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--out", type=Path, default=Path("trial.html"), metavar="FILE",
                        help="Write an offline HTML comparison (default trial.html). Never overwrites a file.")
    output.add_argument("--json", action="store_true", help="Print JSON to stdout instead of writing HTML.")
    args = parser.parse_args(argv)
    if not args.json:
        if args.out.exists() or args.out.is_symlink():
            parser.error(f"Output already exists, choose another --out path ({args.out})")
        if not args.out.parent.is_dir():
            parser.error(f"Missing output directory {args.out.parent}")
    try:
        report = explore(args.seed, args.forces)
        if args.json:
            print(json.dumps(report, separators=(",", ":"), allow_nan=False))
        else:
            from .report import render
            html = render(report)
            with args.out.open("x", encoding="utf-8") as stream:
                stream.write(html)
            print(f"Saved {args.out} with {len(report['cases'])} paired experiments.")
    except ImportError as exc:
        parser.error(f"{exc}\nInstall dependencies with python -m pip install -r panda_lab/requirements.txt")
    except (OSError, RuntimeError, ValueError, FloatingPointError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    sys.exit(main())
