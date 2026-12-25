"""Bake two levels of the actual Go2/G1 visual surfaces for offline WebGL.

Uses the same compiled MuJoCo models as the race. There are no collision
proxies in the output. Each part keeps its local geometry-to-link transform.
Requires the Studio Python or the game Python with fast-simplification.
"""
from __future__ import annotations

import argparse
import base64
import gzip
import json
from pathlib import Path
import struct
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from easyembodied.games.courses import CLASSIC
from easyembodied.games.report import WEB
from tools.game_assets import DEPS, GO2_REV, piano_assets

OUTPUT = WEB / "geometry.js"
PREFIX = "window.RACE_GEOMETRY="
GO2_NOTICE = WEB / "LICENSE-Go2.txt"


def simplify(m, mesh, ratio):
    import fast_simplification
    import numpy as np

    start = m.mesh_vertadr[mesh]
    points = m.mesh_vert[start:start + m.mesh_vertnum[mesh]]
    start = m.mesh_faceadr[mesh]
    faces = m.mesh_face[start:start + m.mesh_facenum[mesh]]
    vertices, inverse = np.unique(points.round(7), axis=0, return_inverse=True)
    triangles = inverse.reshape(-1)[faces]
    target = min(len(faces), max(112 if ratio < .1 else 1100, round(len(faces)*ratio)))
    if target < len(faces):
        vertices, triangles = fast_simplification.simplify(
            vertices.astype(np.float64), triangles.astype(np.int32), target_count=target, agg=6.)
    if (not len(triangles) or not np.isfinite(vertices).all() or
            len(vertices) >= 65536 or triangles.max() >= len(vertices) or triangles.min() < 0):
        raise ValueError(f"Failed mesh conversion {m.mesh(mesh).name}")
    lo, hi = vertices.min(0), vertices.max(0)
    scale = np.maximum(hi-lo, 1e-7) / 65535
    coords = np.rint((vertices-lo)/scale).astype("<u2")
    return coords, triangles.astype("<u2"), lo.tolist(), scale.tolist()


def bake(robot):
    import mujoco as mj
    from playground.race.world import build
    m = build(CLASSIC["canyon"], 2, robot)
    root = m.body("r0_" + ("pelvis" if robot == "g1" else "base_link")).id
    surfaces, pieces, binary = {}, [], bytearray()
    for gi, bid in enumerate(m.geom_bodyid):
        if (m.body_rootid[bid] != root or m.geom_group[gi] == 3 or
                m.geom_type[gi] != mj.mjtGeom.mjGEOM_MESH):
            continue
        mesh = int(m.geom_dataid[gi])
        name = m.mesh(mesh).name
        mat = m.geom_matid[gi]
        rgb = m.mat_rgba[mat] if mat >= 0 else m.geom_rgba[gi]
        pieces.append([int(bid-root), name, m.geom_pos[gi].tolist(), m.geom_quat[gi].tolist(),
                       [round(float(v), 4) for v in rgb[:3]]])
        if name in surfaces:
            continue
        lods = surfaces[name] = []
        for ratio in (.028, .29):
            vertices, faces, lo, scale = simplify(m, mesh, ratio)
            lods.append([len(binary), len(vertices), len(faces), lo, scale])
            binary.extend(vertices.tobytes())
            binary.extend(faces.tobytes())
    if len(surfaces) != m.nmesh:
        raise ValueError("Missing visual mesh")
    info = dict(robot=robot, surfaces=surfaces, pieces=pieces)
    header = json.dumps(info, separators=(",", ":")).encode()
    header += b" " * (-len(header) % 4)
    raw = struct.pack("<I", len(header)) + header + binary
    print(robot, len(pieces), "visual geoms", len(surfaces), "meshes",
          [sum(surfaces[p[1]][level][2] for p in pieces) for level in (0,1)], "triangles")
    return base64.b64encode(gzip.compress(raw, compresslevel=9, mtime=0)).decode("ascii")


def generate():
    sources = [("go2_atomic", "SafeRoboticsLab/go2_atomic_skills", GO2_REV),
               ("unitree_rl_gym", "unitreerobotics/unitree_rl_gym", piano_assets.REVISION)]
    notice = ["/* EasyEmbodied Lab · Author ZZH. Decimated robot surfaces from MuJoCo visual meshes."]
    for name, repo, rev in sources:
        notice.extend([f"https://github.com/{repo}/tree/{rev}", (DEPS/name/"LICENSE").read_text()])
    notice.extend(["Go2 mesh attribution (Unitree Robotics via MuJoCo Menagerie)",
                   "https://github.com/google-deepmind/mujoco_menagerie/blob/"
                   "fb36886b3023db08c198264e1e9956ab202c3e3b/unitree_go2/LICENSE",
                   GO2_NOTICE.read_text(encoding="utf-8")])
    notice.append("*/")
    data = {k: bake(k) for k in ("go2","g1")}
    return "\n".join(notice) + "\n" + PREFIX + json.dumps(data, separators=(",", ":")) + ";\n"


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    result = generate()
    if args.check:
        if OUTPUT.read_text(encoding="utf-8") != result:
            cli.error("Visual pack has changed")
    else:
        OUTPUT.write_text(result, encoding="utf-8")
