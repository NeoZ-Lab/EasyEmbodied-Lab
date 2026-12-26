"""Run the real MuJoCo tray experiment, optionally viewing the measured trajectory."""

import argparse
import json
import math
import sys
import time
from pathlib import Path

from . import assets

NAMES = {"panda": "Franka Emika Panda", "rebot": "Seeed reBot Arm B601-DM"}


def watch(model, rows, fps):
    """Play only the measured joint and free-body states in a separate, disposable viewer."""
    import mujoco as mj
    import mujoco.viewer

    data = mj.MjData(model)
    with mujoco.viewer.launch_passive(model, data) as window:
        with window.lock():
            window.cam.type = mj.mjtCamera.mjCAMERA_FIXED
            window.cam.fixedcamid = model.camera("bench").id
            window.opt.geomgroup[3] = 0
        for row in rows:
            if not window.is_running():
                return
            then = time.monotonic()
            with window.lock():
                data.qpos[:] = row["qpos"]
                data.time = row["t"]
                mj.mj_forward(model, data)
            window.sync()
            time.sleep(max(0.0, 1 / fps - (time.monotonic() - then)))


def execute(args, arms):
    import mujoco
    import numpy

    from . import simulation

    if args.out is not None:
        args.out.mkdir(parents=True, exist_ok=False)
    report = dict(
        timing_hz=simulation.FPS,
        decision_frame=simulation.DECISION,
        shift_mm=args.shift_mm,
        mujoco=mujoco.__version__,
        numpy=numpy.__version__,
        arms={},
    )
    for arm in arms:
        source = assets.panda if arm == "panda" else assets
        source.verify(source.directory())
        model = simulation.scene(arm, source.directory())
        runs = simulation.run(model, arm, args.shift_mm / 1000)
        summary = dict(name=NAMES[arm], revision=source.REVISION, branches={})
        report["arms"][arm] = summary
        for method, result in runs.items():
            rows = result.pop("frames")
            summary["branches"][method] = result
            if args.out:
                path = args.out / f"{arm}-{method}.json"
                path.write_text(json.dumps({"frames": rows}, allow_nan=False), encoding="utf-8")
            if args.view == method:
                print(f"{NAMES[arm]} / {method} · replay of this run", file=sys.stderr)
                viewer = simulation.scene(arm, source.directory(), display=True)
                if viewer.nq != model.nq or viewer.nbody != model.nbody:
                    raise RuntimeError("Display and physics models have different state layouts")
                watch(viewer, rows, simulation.FPS)
    data = json.dumps(report, indent=2, allow_nan=False)
    if args.out:
        (args.out / "summary.json").write_text(data + "\n", encoding="utf-8")
    return data


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", nargs="?", choices=("fetch", "run"), default="run")
    parser.add_argument("--arm", choices=(*NAMES, "both"), default="both")
    parser.add_argument(
        "--shift-mm", type=float, default=34.0, help="Tray command in millimetres, from -34 to 34"
    )
    parser.add_argument(
        "--from-dir",
        type=Path,
        help="Offline fetch for one arm. Use the model directory containing panda.xml or mjcf/.",
    )
    parser.add_argument("--out", type=Path, help="Create a new directory for states and the score report")
    parser.add_argument(
        "--view", choices=("reuse", "rescan"), help="View the chosen branch after simulation"
    )
    args = parser.parse_args(argv)
    arms = list(NAMES) if args.arm == "both" else [args.arm]
    if not math.isfinite(args.shift_mm) or abs(args.shift_mm) > 34:
        parser.error("Use --shift-mm between -34 and 34")
    if args.from_dir and (len(arms) != 1 or args.action != "fetch"):
        parser.error("--from-dir requires fetch and either --arm panda or --arm rebot")
    if args.action == "fetch" and (args.out or args.view):
        parser.error("Use --out or --view with run")
    try:
        if args.action == "fetch":
            for arm in arms:
                source = assets.panda if arm == "panda" else assets
                print(NAMES[arm], source.install(args.from_dir))
        else:
            print(execute(args, arms))
    except ImportError as exc:
        parser.error(f"{exc}. Install the packages in panda_lab/requirements.txt")
    except FileExistsError as exc:
        parser.error(f"{exc}. Choose a fresh output directory")
    except FileNotFoundError as exc:
        parser.error(f"{exc}. Use python -m examples.tray_shift fetch for the robot files")
    except (OSError, ValueError, RuntimeError, FloatingPointError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
