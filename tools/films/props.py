"""Small lab and studio fixtures. All dimensions in metres."""

import random
from math import cos, pi, sin

from .atelier import V, area, ball, box, cyl, lathe, obj, surface


def plant(p, scale=1.0, base="porcelain", seed=21):
    rng = random.Random(seed)
    pot = obj("Planter", None, p)
    pot.scale = (scale,) * 3
    lathe(
        (0, 0, 0),
        [
            (0.058, 0.0002),
            (0.061, 0.001),
            (0.066, 0.008),
            (0.082, 0.124),
            (0.082, 0.137),
            (0.08, 0.14),
            (0.074, 0.14),
            (0.072, 0.138),
            (0.071, 0.125),
        ],
        base,
        pot,
    )
    cyl((0, 0, 0.127), 0.074, 0.009, "panel", 0.002, pot)
    for j in range(24):
        alpha = 2.399 * j
        dr = rng.uniform(0.055, 0.235)
        dz = rng.uniform(0.15, 0.43) - dr * 0.46
        w = rng.uniform(0.016, 0.038)
        verts, faces = [], []
        d = V((cos(alpha), sin(alpha), 0))
        a = V((-sin(alpha), cos(alpha), 0))
        u = V((0, 0, 1))
        for i in range(13):
            t = i / 12
            c = d * (dr * (0.07 + 0.93 * t**1.6)) + u * (
                0.113 + dz * (1 - (1 - t) ** 2.22) - dr * 0.67 * t**5
            )
            wt = (0.002 + 0.98 * sin(t * pi) ** 0.74) * w
            verts.extend(
                [
                    tuple(c + a * (k * wt) + u * ((abs(k) * 0.37 + 0.24 * sin(alpha + t * 4) * k) * wt))
                    for k in [-1, 0, 1]
                ]
            )
            if i:
                for k in [0, 1]:
                    q = (i - 1) * 3 + k
                    faces.append((q, q + 3, q + 4, q + 1))
        mesh = surface("leaf", verts, faces, rng.choice(["leaf", "leaf2", "leaf3"]), angle=70)
        obj("blade", mesh, parent=pot)
    return pot


def window(p, width, height, cols=4, rot=0.0, slats=False):
    parent = obj("lightwell", None, p, (0, 0, rot))
    g = box((0, 0, 0), (0.018, width, height), "window", 0.003, parent)
    g.visible_shadow = False
    for j in range(cols + 1):
        box((-0.02, width * (j / cols - 0.5), 0), (0.075, 0.037, height + 0.05), "graphite", 0.002, parent)
    for j in (-0.5, -0.22, 0.5):
        box((-0.017, 0, height * j), (0.071, width, 0.039), "graphite", 0.002, parent)
    box((-0.087, 0, -height / 2), (0.26, width + 0.11, 0.062), "oakY", 0.006, parent)
    if slats:
        for i in range(round(height / 0.057)):
            box(
                (-0.081, 0, height / 2 - 0.057 * i),
                (0.060, width, 0.005),
                "ivory",
                0.001,
                parent,
                (0, 0.47, 0),
            )
    return parent


def drawers(x, y, z, w=0.46, depth=0.52, body="spruce"):
    box((x, y, z / 2), (depth, w - 0.006, z), "dark", 0.006)
    for i in range(4):
        zg = (i + 0.5) * ((z - 0.046) / 4) + 0.044
        box((x - depth / 2, y, zg), (0.022, w - 0.009, (z - 0.046) / 4 - 0.006), body, 0.003)
        box((x - depth / 2 - 0.016, y, zg + 0.039), (0.034, w * 0.52, 0.019), "graphite", 0.003)
        box((x - depth / 2 - 0.033, y, zg + 0.039), (0.004, w * 0.49, 0.008), "nickel", 0.001)


def room(floor=-0.75):
    # Independent lab beyond the table. The near edge is left open to the camera.
    box((0, 0, floor - 0.036), (10, 10, 0.071), "concrete")
    box((0.27, 1.97, floor + 1.64), (7, 0.08, 3.28), "paint")
    box((-2.32, 0.1, floor + 1.64), (0.08, 6, 3.28), "plaster")
    window((0.28, 1.849, 0.69), 2.67, 1.69, 5, pi / 2, True)
    area((0.12, 1.68, 0.93), (0.19, 0.1, 0.3), 101, 1.52, "c3defd", 1.3)
    for i in range(6):
        root = obj("bay", None, (-1.16 + 0.49 * i, 1.466, floor), (0, 0, pi / 2))
        box((0, 0, 0.411), (0.54, 0.485, 0.82), "slate", 0.006, root)
        for j in range(3):
            z = 0.212 + j * 0.232
            box((-0.271, 0, z), (0.025, 0.478, 0.225), "satin", 0.003, root)
            box((-0.295, 0, z + 0.062), (0.025, 0.188, 0.015), "chrome", 0.003, root)
    box((0.065, 1.451, floor + 0.825), (3, 0.632, 0.062), "maple", 0.007)
    plant((0.865, 1.33, floor + 0.856), 1.3, "chalk", 30)
    plant((-0.67, 1.45, floor + 0.856), 1.12, "ink")
    for i in range(27):
        box((-2.242, i * 0.068 - 0.86, 0.56), (0.092, 0.042, 2.87), "panel", 0.002)
    for z in [0.18, 0.67, 1.16]:
        box((-1.969, 0.22, z), (0.47, 2.09, 0.035), "oakY", 0.003)
        box((-1.82, 0.22, z - 0.019), (0.024, 2.02, 0.008), "whiteLight", 0.002)
        for j in (-1, 1):
            cyl((-1.815, 0.22 + j * 0.934, 0.61), 0.012, 2.25, "black")
    plant((-1.976, -0.343, 0.69), 0.89, "chalk")
    for y in [0.19, 0.74]:
        for i in range(3):
            box((-1.94, y, 0.252 + i * 0.106), (0.265, 0.373, 0.099), "graphite", 0.01)
            box((-1.802, y, 0.252 + i * 0.106), (0.012, 0.106, 0.04), "paper", 0.002)
    for i in range(4):
        box((-1.84, 0.79 - i * 0.25, 0.82), (0.13, 0.2, 0.23), "indigo", 0.008)
        for j in range(3):
            ball((-1.774, 0.741 - i * 0.25 + j * 0.022, 0.872), 0.004, "pilot" if j % 2 else "amber")
    area((1.26, -0.86, 1.58), (0.23, 0.0, 0.17), 75, 1.33, "fff3e3", 0.86)
    area((-1.05, -0.21, 0.83), (0.14, 0, 0.24), 46, 0.38, "ffdda4", 1.25)
    area((0.14, -1.3, 0.54), (0.17, 0, 0.26), 14, 0.16, "deeaff", 1.28)
    area((2.0, 4.8, 4.0), (0.15, 0, 0.11), 1.02, 0.115, "fff0d2", typ="SUN")
