"""Convert verified local MJCF meshes and measured poses into a Blender input directory.

Run this command in the MuJoCo environment. No model files are downloaded.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import mujoco as mj
import numpy as np

from .takes import SCENES, scene_name


def export_rig(model, folder: Path, name: str):
    bodies = [model.body(i).name for i in range(model.nbody)]
    geoms, arrays = [], {}
    for i in range(model.ngeom):
        geom = model.geom(i)
        # All task-specific props are built by the scene modules. Only the
        # original visual robot meshes need to cross the environment boundary.
        if model.geom_type[i] != mj.mjtGeom.mjGEOM_MESH:
            continue
        if model.geom_group[i] == 3 or model.geom_rgba[i, 3] <= 0 or "collision" in geom.name:
            continue
        mi = int(model.geom_matid[i])
        j = int(model.geom_dataid[i])
        mesh = model.mesh(j).name or f"mesh_{j}"
        vi, fi = model.mesh_vertadr[j], model.mesh_faceadr[j]
        arrays["v." + mesh] = model.mesh_vert[vi : vi + model.mesh_vertnum[j]]
        arrays["f." + mesh] = model.mesh_face[fi : fi + model.mesh_facenum[j]]
        geoms.append(
            dict(
                bid=int(model.geom_bodyid[i]),
                t=geom.pos.tolist(),
                q=geom.quat.tolist(),
                mesh=mesh,
                mat=model.mat(mi).name if mi >= 0 else "",
                rgba=(model.mat_rgba[mi] if mi >= 0 else geom.rgba).tolist(),
            )
        )
    meta = dict(bodies=bodies, geoms=geoms)
    (folder / (name + ".json")).write_text(json.dumps(meta), encoding="utf-8")
    np.savez(folder / (name + ".npz"), **arrays)


def checked_poses(model, rows, paired):
    poses = np.array([r["pose"] for r in rows], dtype=np.float64)
    if not len(rows) or poses.shape != (len(rows), (model.nbody - 1) * 7):
        raise ValueError("Recording does not match this model's world-pose layout")
    poses = poses.reshape(len(rows), model.nbody - 1, 7)
    if not np.isfinite(poses).all() or not np.allclose(
        np.linalg.norm(poses[..., 3:], axis=-1), 1.0, rtol=0, atol=2e-6
    ):
        raise ValueError("Non-finite pose or non-unit quaternion")
    if paired:
        # Re-evaluate the recorded joint states with the actual arm before export.
        d = mj.MjData(model)
        for tick, row in enumerate(rows):
            d.qpos[:] = row["qpos"]
            mj.mj_forward(model, d)
            actual = np.hstack((d.xpos[1:], d.xquat[1:]))
            if row["t"] != tick / 25 or not np.allclose(actual, poses[tick], atol=1e-8, rtol=0):
                raise ValueError(f"Joint and world poses disagree at frame {tick}")
    return poses


def indicators(name, row):
    # Copy only the measurements needed to drive the practical lights.
    if name == "piano":
        return {"registers": {"active": row["registers"]["active"]}}
    if name == "relay":
        return {"relay": {k: row["relay"][k] for k in ("high", "latched", "pad")}}
    return {}


def load_model(name, source):
    if name in ("panda", "rebot"):
        from examples.tray_shift import assets, simulation

        upstream = assets.panda if name == "panda" else assets
        info = json.loads((source / "summary.json").read_text(encoding="utf-8"))
        if info["arms"][name]["revision"] != upstream.REVISION:
            raise ValueError("Arm revision does not match the pinned robot")
        upstream.verify(upstream.directory())
        return simulation.scene(name, upstream.directory())
    if name == "piano":
        from playground.instrument import rig

        return rig()
    if name == "kitchen":
        from playground.kitchen_rig import counter

        return counter()
    if name == "relay":
        from playground.relay_rig import world

        return world()
    if name == "home":
        from playground.workbench import workcell

        return workcell(True)
    raise ValueError(name)


def prepare(source: Path, destination: Path, takes):
    # Never overwrite an existing cache or a user's original evidence.
    destination.mkdir(exist_ok=False, parents=True)
    for name in dict.fromkeys(scene_name(take) for take in takes):
        model = load_model(name, source)
        export_rig(model, destination, name)
        for take in (t for t in takes if scene_name(t) == name):
            rows = json.loads((source / f"{take}.json").read_text(encoding="utf-8"))["frames"]
            pose = checked_poses(model, rows, name in ("panda", "rebot"))
            np.save(destination / f"{take}.npy", pose)
            values = [indicators(name, r) for r in rows]
            (destination / f"{take}.events.json").write_text(json.dumps(values), encoding="utf-8")
            print(take, len(rows), "frames", model.nbody - 1, "bodies")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path, help="Local run directory with TAKE.json files")
    p.add_argument("destination", type=Path, help="Fresh directory outside the checkout")
    p.add_argument("takes", nargs="+", choices=list(SCENES))
    args = p.parse_args()
    prepare(args.source, args.destination, args.takes)
