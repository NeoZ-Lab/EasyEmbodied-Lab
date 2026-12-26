"""Procedural set construction and rigid-body import for Blender 4.5 / Cycles."""

from __future__ import annotations

import json
import math
import os
from math import atan2, cos, pi, radians, sin, tau
from pathlib import Path

# Importing the wheel also registers bmesh and mathutils.
import bpy  # isort: skip
import bmesh
import numpy as np
from mathutils import Quaternion, Vector

V = Vector
X = (pi / 2, 0, 0)
Y = (0, pi / 2, 0)
YZ = (pi / 2, 0, pi / 2)
NX = (pi / 2, 0, -pi / 2)
Ry = (0, 0, pi / 2)
mats = {}
shapes = {}
fonts = {}
scene = None


def col(value):
    if isinstance(value, str):
        return tuple(((int(value[i : i + 2], 16) / 255.0 + 0.055) / 1.055) ** 2.4 for i in (0, 2, 4)) + (
            1.0,
        )
    return tuple(value) if len(value) == 4 else (*value, 1.0)


def mat(label, tint, rough=0.38, metal=0.0, coat=0.0, glow=0.0, grain=None):
    if label in mats:
        return mats[label]
    m = bpy.data.materials.new(label)
    m.use_nodes = True
    m.diffuse_color = col(tint)
    mats[label] = m
    nodes = m.node_tree.nodes
    link = m.node_tree.links.new
    b = nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = col(tint)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if coat:
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Coat Roughness"].default_value = 0.17
    if glow:
        b.inputs["Emission Color"].default_value = col(tint)
        b.inputs["Emission Strength"].default_value = glow
        # A practical lamp in view. Only the matching area light is sampled.
        m.cycles.emission_sampling = "NONE"
    if grain:
        low, high, scale, amp, depth = grain
        tc = nodes.new("ShaderNodeTexCoord")
        factor = nodes.new("ShaderNodeVectorMath")
        factor.operation = "MULTIPLY"
        factor.inputs[1].default_value = scale
        link(tc.outputs["Object"], factor.inputs[0])
        texture = nodes.new("ShaderNodeTexNoise")
        texture.inputs["Scale"].default_value = 1
        texture.inputs["Roughness"].default_value = 0.60
        texture.inputs["Detail"].default_value = 4.2
        texture.inputs["Distortion"].default_value = 0.21 if max(scale) / min(scale) > 4 else 0.09
        link(factor.outputs[0], texture.inputs["Vector"])
        ramp = nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.19
        ramp.color_ramp.elements[1].position = 0.79
        ramp.color_ramp.elements[0].color = col(low)
        ramp.color_ramp.elements[1].color = col(high)
        link(texture.outputs["Fac"], ramp.inputs[0])
        link(ramp.outputs["Color"], b.inputs["Base Color"])
        if amp:
            bump = nodes.new("ShaderNodeBump")
            bump.inputs["Strength"].default_value = amp
            bump.inputs["Distance"].default_value = depth
            link(texture.outputs["Fac"], bump.inputs["Height"])
            link(bump.outputs["Normal"], b.inputs["Normal"])
    return m


def palette():
    """Author swatches in sRGB and evaluate procedural grain in local, metric space."""
    for spec in [
        ("porcelain", "f5f2ec", 0.23, 0.02, 0.34),
        ("ivory", "ebece8", 0.3, 0.12, 0.18),
        ("pearl", "dee3e5", 0.285, 0.37, 0.24),
        ("alloy", "b6bec1", 0.29, 0.67, 0.18),
        ("nickel", "9aa6ad", 0.245, 0.89),
        ("chrome", "c6ced3", 0.185, 0.98),
        ("steel", "58616a", 0.265, 0.84),
        ("graphite", "373e46", 0.32, 0.62, 0.1),
        ("dark", "262c31", 0.39, 0.24),
        ("black", "15181d", 0.34, 0.11),
        ("rubber", "22252a", 0.67, 0.03),
        ("gap", "090c0e", 0.72),
        ("ebony", "12161b", 0.225, 0.14, 0.19),
        ("glass", "090f17", 0.135, 0.32, 0.48),
        ("tinted", "192832", 0.15, 0.42, 0.52),
        ("ink", "1f3a42", 0.31, 0.28),
        ("spruce", "1c5653", 0.43, 0.11, 0.08),
        ("teal", "007b79", 0.29, 0.12, 0.2),
        ("red", "bd3623", 0.28, 0.16, 0.26),
        ("apricot", "ee7132", 0.28, 0.31, 0.18),
        ("saffron", "f8b623", 0.32, 0.21, 0.28),
        ("copper", "a7613a", 0.29, 0.79),
        ("bronze", "c09258", 0.26, 0.84),
        ("brass", "d1ae70", 0.225, 0.84),
        ("ice", "7ce8ff", 0.22, 0.2, 0.2, 2.1),
        ("pilot", "69ffcc", 0.22, 0.2, 0.2, 3.0),
        ("amber", "ffaf44", 0.22, 0.2, 0.2, 3.0),
        ("alert", "ff603b", 0.2, 0.1, 0.1, 2.3),
        ("whiteLight", "fff0d1", 0.4, 0, 0, 6.5),
        ("tube", "eeffff", 0.38, 0, 0, 5.0),
        ("window", "cde6fc", 0.4, 0, 0, 3.8),
        ("felt", "992423", 0.88),
        ("jade", "b5cfbe", 0.42, 0.08),
        ("satin", "647985", 0.43, 0.32),
        ("chalk", "e0dac7", 0.61),
        ("indigo", "1f4459", 0.44, 0.18),
        ("stone", "8a9392", 0.58, 0.06),
        ("leaf", "325636", 0.48),
        ("leaf2", "567e40", 0.37),
        ("leaf3", "213e27", 0.47),
    ]:
        mat(*spec)
    for m, a, b, dims, rough, strength, depth in [
        ("oak", "a57049", "e2bf92", (2.7, 96, 96), 0.43, 0.16, 0.00035),
        ("maple", "b6885f", "f3d5a6", (1.44, 77, 112), 0.44, 0.18, 0.0004),
        ("oakY", "905e38", "d09968", (98, 2.2, 98), 0.42, 0.17, 0.00035),
        ("oakZ", "704429", "af7851", (98, 92, 2.2), 0.39, 0.16, 0.00035),
        ("walnut", "362018", "835132", (96, 2.1, 91), 0.32, 0.19, 0.00042),
        ("smoked", "291715", "653e2a", (3.0, 97, 109), 0.37, 0.16, 0.0003),
        ("panel", "21150f", "835237", (71, 85, 1.86), 0.47, 0.13, 0.0004),
        ("cork", "885231", "ce9455", (219, 219, 219), 0.73, 0.33, 0.00066),
        ("concrete", "676e71", "adb0b0", (1.72, 1.72, 2.1), 0.435, 0.26, 0.0025),
        ("paint", "bbb6ab", "e8e2d9", (8.2, 8.2, 8.2), 0.74, 0.13, 0.0015),
        ("plaster", "525c63", "848d93", (5, 5, 5), 0.71, 0.14, 0.0012),
        ("slate", "25292e", "353a40", (28, 28, 28), 0.58, 0.16, 0.0007),
        ("stoneTop", "aba9a1", "dfddd2", (22, 22, 22), 0.365, 0.18, 0.00045),
        ("epoxy", "58656b", "758185", (3, 3, 3), 0.325, 0.07, 0.001),
        ("paper", "e1dfd4", "f1ede0", (27, 27, 27), 0.69, 0.1, 0.0006),
        ("fabric", "252426", "383b3e", (146, 146, 146), 0.85, 0.22, 0.001),
    ]:
        mat(m, a, rough, grain=(a, b, dims, strength, depth))


def init(threads=32, size=(1280, 720), samples=12, exposure=-0.55):
    """Start a new empty Cycles instance in this process. Never run in an open GUI session."""
    global scene
    bpy.ops.wm.read_factory_settings(use_empty=True)
    shapes.clear()
    mats.clear()
    fonts.clear()
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.render.threads_mode = "FIXED"
    scene.render.threads = threads
    scene.render.resolution_x, scene.render.resolution_y = size
    scene.render.resolution_percentage = 100
    scene.render.fps = 25
    scene.render.use_persistent_data = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.compression = 12
    scene.render.use_file_extension = True
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = exposure
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 3
    scene.cycles.transmission_bounces = 2
    scene.cycles.transparent_max_bounces = 2
    scene.cycles.filter_glossy = 0.75
    scene.cycles.sample_clamp_indirect = 4.0
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.cycles.use_animated_seed = False
    scene.cycles.use_light_tree = True
    scene.world = bpy.data.worlds.new("Ambient")
    scene.world.use_nodes = True
    world("c4d8f6", 0.345)
    camera = bpy.data.cameras.new("Lens")
    camera.clip_start = 0.008
    camera.clip_end = 140.0
    camera.sensor_fit = "HORIZONTAL"
    scene.camera = obj("Camera", camera, (0, 0, 3))
    palette()
    return scene


def world(color, energy):
    bg = scene.world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = col(color)
    bg.inputs["Strength"].default_value = energy


def orient(o, r):
    """Accept XYZ Euler angles or a WXYZ quaternion, matching MuJoCo."""
    if r is not None:
        if len(r) == 4:
            o.rotation_mode = "QUATERNION"
            o.rotation_quaternion = r
        else:
            o.rotation_euler = r
    return o


def obj(name, data, p=(0, 0, 0), r=None, parent=None):
    o = bpy.data.objects.new(name, data)
    scene.collection.objects.link(o)
    if parent is not None:
        o.parent = parent
    o.location = p
    return orient(o, r)


def surface(name, vs, faces, m=None, smooth=True, angle=38):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vs, [], faces)
    mesh.update()
    if smooth and mesh.polygons:
        mesh.polygons.foreach_set("use_smooth", np.ones(len(mesh.polygons), np.bool_))
        mesh.set_sharp_from_angle(angle=radians(angle))
    if m is not None:
        mesh.materials.append(mats[m])
    return mesh


def geom(tag, p, sizes, m, bevel=0.0, parent=None, r=None, n=48):
    if tag == "box":
        bevel = min(bevel, min(sizes) * 0.49)
    elif tag == "cyl":
        bevel = min(bevel, sizes[0] * 0.98, sizes[1] * 0.49)
    key = (tag, tuple(sizes), m, bevel, n)
    if key not in shapes:
        bm = bmesh.new()
        if tag == "box":
            bmesh.ops.create_cube(bm, size=1.0)
            bmesh.ops.scale(bm, vec=sizes, verts=bm.verts[:])
        elif tag == "cyl":
            rad, height = sizes
            bmesh.ops.create_cone(bm, segments=n, radius1=rad, radius2=rad, depth=height, cap_ends=True)
        elif tag == "ball":
            bmesh.ops.create_uvsphere(bm, u_segments=n, v_segments=n // 2, radius=1.0)
            bmesh.ops.scale(bm, vec=sizes, verts=bm.verts[:])
        if bevel > 0:
            edges = bm.edges[:] if tag == "box" else [e for e in bm.edges if e.calc_face_angle() > 0.6]
            bmesh.ops.bevel(
                bm,
                geom=edges,
                offset=bevel,
                segments=4 if bevel > 0.0018 else 3,
                affect="EDGES",
                profile=0.5,
                clamp_overlap=True,
            )
        bm.normal_update()
        mesh = bpy.data.meshes.new(tag)
        bm.to_mesh(mesh)
        bm.free()
        if tag != "box" or bevel > 0:
            mesh.polygons.foreach_set("use_smooth", np.ones(len(mesh.polygons), np.bool_))
            mesh.set_sharp_from_angle(angle=radians(44))
        mesh.materials.append(mats[m])
        shapes[key] = mesh
    o = obj(m, shapes[key], p, r, parent)
    if bevel > 0:
        mod = o.modifiers.new("Normals", "WEIGHTED_NORMAL")
        mod.keep_sharp = True
        mod.weight = 72
    return o


def box(p, d, m, b=0.0, h=None, r=None):
    """Centre, full dimensions, material, bevel, parent body and local rotation."""
    return geom("box", p, d, m, b, h, r)


def cyl(p, radius, depth, m, b=0.0, h=None, r=None, n=48):
    """Local Z is the axis. The remaining arguments follow box()."""
    return geom("cyl", p, (radius, depth), m, b, h, r, n)


def ball(p, s, m, h=None, r=None, n=28):
    return geom("ball", p, (s, s, s) if isinstance(s, (int, float)) else s, m, 0.0, h, r, n)


def rod(a, z, rad, m, h=None, b=0, n=20):
    a, z = V(a), V(z)
    return cyl((a + z) / 2, rad, (z - a).length, m, b, h, (z - a).to_track_quat("Z", "Y"), n)


def linkbox(a, z, w, t, m, b, h=None):
    a, z = V(a), V(z)
    delta = z - a
    return box(
        (z + a) / 2,
        (delta.length, w, t),
        m,
        b,
        h,
        (0, -atan2(delta.z, math.hypot(delta.x, delta.y)), atan2(delta.y, delta.x)),
    )


def lathe(p, profile, m, h=None, r=None, n=80):
    key = ("lathe", tuple(map(tuple, profile)), m, n)
    if key not in shapes:
        vs = [(rad * cos(k * tau / n), rad * sin(k * tau / n), z) for rad, z in profile for k in range(n)]
        faces = [
            (i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
            for i in range(len(profile) - 1)
            for j in range(n)
        ]
        shapes[key] = surface("turned", vs, faces, m, angle=53)
    return obj(m, shapes[key], p, r, h)


def ring(p, rad, tube, m, h=None, r=None, n=60):
    return lathe(
        p, [(rad + tube * cos(tau * i / 10), tube * sin(tau * i / 10)) for i in range(11)], m, h, r, n
    )


def cord(points, radius, m, h=None, smooth=True):
    c = bpy.data.curves.new("line", "CURVE")
    c.dimensions = "3D"
    c.resolution_u = 8
    c.bevel_depth = radius
    c.bevel_resolution = 3
    c.use_fill_caps = True
    spline = c.splines.new("BEZIER" if smooth else "POLY")
    if smooth:
        spline.bezier_points.add(len(points) - 1)
        for pt, co in zip(spline.bezier_points, points):
            pt.co = co
            pt.handle_left_type = "AUTO"
            pt.handle_right_type = "AUTO"
    else:
        spline.points.add(len(points) - 1)
        for pt, co in zip(spline.points, points):
            pt.co = (*co, 1.0)
    c.materials.append(mats[m])
    return obj(m, c, parent=h)


def screw(p, rad=0.004, h=None, r=None, finish="nickel"):
    o = cyl(p, rad, rad * 0.37, finish, rad * 0.083, h, r, n=20)
    cyl((0, 0, rad * 0.186), rad * 0.48, rad * 0.032, "gap", 0, o, n=6)
    return o


def label(caption, p, hgt, m, r=None, h=None, face="Bold", align="CENTER"):
    path = Path(os.environ.get("EEL_LATO_DIR", "/usr/share/fonts/truetype/lato")) / f"Lato-{face}.ttf"
    if path.exists() and face not in fonts:
        fonts[face] = bpy.data.fonts.load(str(path))
    c = bpy.data.curves.new("mark", "FONT")
    if face in fonts:
        c.font = fonts[face]
    c.body = caption
    c.align_x = align
    c.align_y = "CENTER"
    c.size = hgt * 1.42
    c.space_character = 1.06
    c.materials.append(mats[m])
    return obj("print", c, p, r, h)


def area(p, t, energy, size, color="ffffff", side=None, typ="AREA"):
    lamp = bpy.data.lights.new("soft", typ)
    lamp.color = col(color)[:3]
    lamp.energy = energy
    if typ == "AREA":
        lamp.shape = "RECTANGLE" if side else "DISK"
        lamp.size = size
        if side:
            lamp.size_y = side
    else:
        lamp.angle = size
    return obj("light", lamp, p, (V(t) - V(p)).to_track_quat("-Z", "Y"))


def camera(p, t, lens=52.0, focus=None, fstop=5.6, roll=0.0):
    a = scene.camera
    a.location = p
    rot = (V(t) - V(p)).to_track_quat("-Z", "Y")
    if roll:
        rot = rot @ Quaternion((0, 0, 1), roll)
    orient(a, rot)
    a.data.lens = lens
    a.data.dof.use_dof = bool(fstop)
    if fstop:
        a.data.dof.focus_distance = (V(t if focus is None else focus) - V(p)).length
        a.data.dof.aperture_fstop = fstop
        a.data.dof.aperture_blades = 8


class Rig:
    """Rigid world poses become Blender parents. Each mesh retains its local MuJoCo transform."""

    def __init__(self, folder, name):
        self.folder = Path(folder)
        self.name = name
        meta = json.loads((self.folder / f"{name}.json").read_text())
        self.names = meta["bodies"]
        self.parents = [None] + [obj(n or "anchor", None) for n in self.names[1:]]
        self.b = {n: p for n, p in zip(self.names, self.parents) if n}
        self.arrays = np.load(self.folder / f"{name}.npz", allow_pickle=False)
        self.geoms = meta["geoms"]
        self.cache = {}
        self.dynamic = []

    def read(self, take):
        self.rows = np.load(self.folder / f"{take}.npy")
        self.events = json.loads((self.folder / f"{take}.events.json").read_text())
        self.take = take
        self.set(0)

    def set(self, tick):
        self.tick = tick
        self.event = self.events[tick]
        for parent, row in zip(self.parents[1:], self.rows[tick]):
            parent.location = row[:3]
            parent.rotation_mode = "QUATERNION"
            parent.rotation_quaternion = Quaternion(row[3:]).normalized()
        for callback in self.dynamic:
            callback(self)

    def mesh(self, g, m):
        key = g["mesh"]
        if (key, m) not in self.cache:
            v = self.arrays["v." + key]
            faces = self.arrays["f." + key]
            self.cache[key, m] = surface(key, v.tolist(), faces.tolist(), m, angle=36)
        return obj(key, self.cache[key, m], g["t"], g["q"], self.parents[g["bid"]])

    def xyz(self, n, ofs=(0, 0, 0), t=None):
        if t is None:
            h = self.b[n]
            return h.location + h.rotation_quaternion @ V(ofs)
        a = self.rows[t, self.names.index(n) - 1]
        return V(a[:3]) + Quaternion(a[3:]) @ V(ofs)


def image(path):
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
