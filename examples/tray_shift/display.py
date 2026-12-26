"""Native MuJoCo playback set. Only the viewer loads the additional scenery."""

from math import cos, sin, tau

import numpy as np

from playground.common import box, cyl, elem, rgba, s


def camera(node, name, eye, target, fovy):
    forward = np.subtract(target, eye)
    right = np.cross(forward, [0.0, 0.0, 1.0])
    up = np.cross(right, forward)
    elem(node, "camera", name=name, pos=eye, xyaxes=[*right, *up], fovy=fovy)


def decorate(root):
    # MuJoCo 3.3 does not colour the split STL parts from metallic/roughness alone.
    palette = {
        "anodized_grey": "555e66",
        "hardware_black": "242931",
        "matte_black": "181c21",
        "seeed_yellow": "f5a400",
        "silver_trim": "afb6bc",
        "gripper_base_metal": "7f888e",
        "gripper_finger_black": "1a1d23",
        "gripper_carriage_grey": "858c95",
        "gripper_rack_metal": "7d858a",
        "gripper_hardware_black": "1b2024",
        "gripper_seeed_yellow": "f5a400",
    }
    node = root.find("worldbody")
    for material in root.findall("asset/material"):
        key = material.get("name", "").removesuffix("_mat")
        if key in palette:
            material.set("rgba", s(rgba(palette[key])))
    for g in node.iter("geom"):
        if g.get("name", "").endswith("_collision"):
            g.set("group", "3")
    asset = root.find("asset")
    elem(
        asset,
        "texture",
        type="skybox",
        builtin="gradient",
        width=256,
        height=1536,
        rgb1=[0.14, 0.19, 0.23],
        rgb2=[0.59, 0.64, 0.68],
    )
    vis = root.find("visual")
    if vis is None:
        vis = elem(root, "visual")
    head = vis.find("headlight")
    if head is None:
        head = elem(vis, "headlight")
    head.attrib.update(diffuse=".38 .39 .4", ambient=".34 .36 .39", specular=".11 .11 .11")
    light = node.find("light")
    light.attrib.update(
        pos=".9 -.7 1.65",
        dir="-.4 .53 -1",
        directional="true",
        diffuse=".6 .565 .5",
        specular=".4 .39 .36",
    )
    elem(
        node,
        "light",
        pos=[-0.38, 0.8, 0.97],
        dir=[0.45, -0.6, -0.75],
        directional=True,
        diffuse=[0.26, 0.31, 0.38],
        specular=[0.16, 0.18, 0.21],
        castshadow=False,
    )
    camera(node, "grip", [0.834, -0.156, 0.29], [0.405, 0.018, 0.111], 32)
    camera(node, "coaster", [0.876, -0.617, 0.374], [0.403, -0.124, 0.121], 37)
    box(node, [0.24, 0, -0.064], [1.025, 0.91, 0.028], "293439")
    box(node, [0, 0, -0.794], [5.6, 5.6, 0.055], "77858b")
    for sx in (-1, 1):
        for sy in (-1, 1):
            box(node, [0.24 + sx * 0.44, 0.38 * sy, -0.424], [0.062, 0.062, 0.692], "69737c")
            cyl(node, [0.24 + sx * 0.44, 0.38 * sy, 0.0003], 0.0085, 0.0006, "38454b")
        box(node, [0.405 + 0.056 * sx, 0, 0.021], [0.009, 0.248, 0.0007], "798085")
    cyl(node, [0, 0, 0.0005], 0.117, 0.001, "8d969b")
    for j in range(8):
        a = tau * j / 8
        cyl(node, [0.106 * cos(a), 0.106 * sin(a), 0.0011], 0.0046, 0.0007, "1b2429")
    for k in range(-12, 13):
        box(node, [0.516, k * 0.01, 0.00025], [0.023 if k % 5 == 0 else 0.01, 0.0013, 0.0005], "49515a")
    box(node, [0.11, 1.41, 0.37], [5.2, 0.035, 2.32], "898e91")
    box(node, [-1.29, 0, 0.37], [0.035, 3.42, 2.32], "465258")
    box(node, [0.21, 1.08, 0.025], [2.86, 0.55, 0.05], "b4835e")
    for j in range(6):
        x = -0.959 + j * 0.468
        for k in range(3):
            box(node, [x, 1.1, -0.127 - 0.254 * k], [0.465, 0.529, 0.252], "304b50")
            box(node, [x, 0.825, -0.067 - 0.254 * k], [0.168, 0.023, 0.015], "9aa7aa")
    for j in range(13):
        box(node, [0.12, 1.373, 0.181 + 0.06 * j], [2.37, 0.046, 0.038], "c9d1d5")
    for j in (-1, 1):
        box(node, [0.12 + j * 1.192, 1.365, 0.55], [0.054, 0.083, 0.93], "3f515b")
    for j in range(3):
        box(node, [-1.087, 0.4, 0.22 + 0.358 * j], [0.397, 1.85, 0.027], "b48859")
        box(node, [-1.054, 0.139 + 0.351 * j, 0.342], [0.227, 0.303, 0.217], "27303a")
        box(node, [-0.939, 0.139 + 0.351 * j, 0.33], [0.006, 0.122, 0.039], "dddcd5")
