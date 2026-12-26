"""Render a still or a range of measured poses with Blender's Python wheel.

Run in a separate Python process with bpy installed. This command starts with
an empty Blender scene. It never opens or modifies a user's .blend file.
"""

import argparse
import os
from pathlib import Path

from .takes import SCENES, scene_name, tray_camera


def render(folder: Path, destination: Path, take, start, count, threads, width, samples):
    from . import atelier, bench, kitchen, piano, relay

    name = scene_name(take)
    sets = {
        "piano": piano,
        "kitchen": kitchen,
        "relay": relay,
        "home": bench,
        "panda": bench,
        "rebot": bench,
    }
    is_tray = name in ("panda", "rebot")
    size = (width, width if is_tray else width // 2)
    atelier.init(threads, size, samples)
    rig = atelier.Rig(folder, name)
    rig.read(take)
    if start < 0 or count < 1 or start + count > len(rig.rows):
        raise ValueError(f"{take} contains frames 0 through {len(rig.rows) - 1}")
    destination.mkdir(parents=True, exist_ok=True)
    module = sets[name]
    module.build(rig)
    try:
        for tick in range(start, start + count):
            result = destination / f"{take}-{tick:04d}.png"
            if result.exists():
                raise FileExistsError(result)
            rig.set(tick)
            if is_tray:
                bench.paircam(rig, tray_camera(take, tick))
            else:
                module.shot(rig)
            atelier.image(result)
    finally:
        rig.arrays.close()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("cache", type=Path)
    cli.add_argument("destination", type=Path)
    cli.add_argument("take", choices=list(SCENES))
    cli.add_argument("--frame", type=int, required=True, help="First original frame, starting at zero")
    cli.add_argument("--count", type=int, default=1)
    cli.add_argument("--width", type=int, default=960)
    cli.add_argument("--threads", type=int, default=min(os.cpu_count() or 1, 8))
    cli.add_argument("--samples", type=int, default=12)
    args = cli.parse_args()
    if args.width < 64 or args.threads <= 0 or args.samples < 1:
        cli.error("Width must be at least 64. Thread and sample counts must be positive.")
    render(
        args.cache,
        args.destination,
        args.take,
        args.frame,
        args.count,
        args.threads,
        args.width,
        args.samples,
    )
