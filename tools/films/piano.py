"""Two-hand instrument set with 88 independent keys and live travel indicators."""

from math import cos, pi, sin

import numpy as np

from .atelier import (
    Y,
    area,
    ball,
    box,
    camera,
    cyl,
    label,
    mat,
    mats,
    ring,
    screw,
    world,
)
from .props import plant
from .unit import g1, hands

WHITE = tuple(n for n in range(21, 109) if n % 12 in (0, 2, 4, 5, 7, 9, 11))
MID = (WHITE.index(52) + WHITE.index(76)) / 2
PITCH = 0.0235
LEVEL = 0.836
BOARD = 0.488


def y(n):
    if n in WHITE:
        return (MID - WHITE.index(n)) * PITCH
    return (y(n - 1) + y(n + 1)) * 0.5


def board(rig):
    c = (y(21) + y(108)) / 2
    w = y(21) - y(108) + 0.109
    mat("keytop", "f6f4ea", 0.245, 0, 0.27)
    mat("housing", "282a2e", 0.32, 0.55, 0.23)
    mat("ebon", "151619", 0.259, 0.11, 0.28)
    mat("feltRed", "911c27", 0.78, 0.04)
    led = {}
    for note in range(21, 109):
        h = rig.b[f"key{note}"]
        if note in WHITE:
            # Notches on each side leave room for the raised black-key caps.
            up = 0.01121 if note == 21 or note - 1 in WHITE else 0.0049
            down = 0.01121 if note == 108 or note + 1 in WHITE else 0.0049
            box((-0.118, 0, 0), (0.064, 0.02236, 0.018), "keytop", 0.00076, h)
            box((-0.04326, (up - down) / 2, 0), (0.0865, up + down, 0.01799), "keytop", 0.00033, h)
            box((-0.1498, 0, 0.0069), (0.0025, 0.02232, 0.00418), "keytop", 0.00067, h)
            box((-0.1179, 0, -0.0085), (0.061, 0.02234, 0.004), "ivory", 0.0004, h)
        else:
            box((-0.0432, 0, -0.003), (0.0856, 0.0126, 0.017), "ebon", 0.00112, h)
            box((-0.044, 0, 0.00485), (0.079, 0.0116, 0.0013), "black", 0.00062, h)
        light = box((0.497, y(note), 0.8516), (0.008, 0.0082, 0.0014), "G1dark", 0.0006)
        light.material_slots[0].link = "OBJECT"
        led[note] = light

    def depress(r):
        for n, light in led.items():
            hit = n in r.event["registers"]["active"]
            light.material_slots[0].material = mats[("ice" if n < 64 else "amber") if hit else "G1dark"]

    rig.dynamic.append(depress)
    # Keybed, solid cheeks, felt, brass strip and encoder deck.
    box((0.511, c, 0.777), (0.38, w, 0.065), "housing", 0.009)
    box((0.509, c, 0.749), (0.386, w + 0.002, 0.015), "walnut", 0.004)
    box((0.414, c, 0.810), (0.163, w - 0.082, 0.009), "gap", 0.001)
    box((0.322, c, 0.808), (0.013, w - 0.078, 0.018), "ebony", 0.003)
    box((0.322, c, 0.817), (0.0125, w - 0.078, 0.0017), "bronze", 0.00062)
    box((0.491, c, 0.837), (0.006, w - 0.083, 0.021), "feltRed", 0.0013)
    box((0.595, c, 0.831), (0.204, w - 0.073, 0.038), "housing", 0.004)
    box((0.497, c, 0.8505), (0.013, w - 0.076, 0.001), "black", 0.00026)
    box((0.504, c, 0.8508), (0.0017, w - 0.079, 0.0016), "nickel", 0.00042)
    box((0.674, c, 0.85), (0.032, w - 0.084, 0.006), "ebony", 0.002)
    box((0.673, c, 0.853), (0.002, w - 0.084, 0.0011), "bronze", 0.00031)
    box((0.684, c, 0.788), (0.042, w - 0.071, 0.14), "walnut", 0.003)
    # Centre display and encoders. The raised LED rail is driven by the recorded key states.
    box((0.586, c, 0.852), (0.12, 0.42, 0.011), "graphite", 0.004)
    box((0.584, c, 0.859), (0.085, 0.196, 0.004), "glass", 0.002)
    label("STAGE   /   88", (0.594, c + 0.018, 0.8612), 0.014, "ice", (0, 0, -pi / 2))
    for j in range(17):
        box(
            (0.567, c + 0.077 - 0.0092 * j, 0.8613),
            (0.003 + 0.011 * abs(sin(j * 0.63)), 0.005, 0.00025),
            "ice" if j < 13 else "amber",
            0.0001,
        )
    for sign in (-1, 1):
        yy = c + sign * (w / 2 - 0.0212)
        box((0.518, yy, 0.818), (0.381, 0.042, 0.108), "smoked", 0.005)
        box((0.52, yy, 0.872), (0.376, 0.038, 0.002), "walnut", 0.00087)
        box((0.521, yy - sign * 0.0208, 0.862), (0.367, 0.002, 0.016), "bronze", 0.00083)
        for x in (0.357, 0.666):
            screw((x, yy, 0.873), 0.003, finish="bronze")
        for off in (-0.007, 0.103):
            xs = 0.476 + off
            box((xs, yy - sign * 0.045, 0.391), (0.056, 0.055, 0.72), "graphite", 0.004)
            box((xs, yy - sign * 0.045, 0.71), (0.074, 0.067, 0.064), "walnut", 0.006)
        box((0.524, yy - sign * 0.044, 0.038), (0.317, 0.09, 0.067), "smoked", 0.008)
        knob = cyl((0.583, c + sign * 0.153, 0.864), 0.024, 0.015, "nickel", 0.0016)
        cyl((0, 0, 0.0075), 0.021, 0.005, "dark", 0.001, knob)
        box((-0.016, 0, 0.0106), (0.009, 0.002, 0.001), "ivory", 0.00041, knob, r=(0, 0, -sign * 0.21))
        for j in range(14):
            a = pi * (0.24 + j * 0.117)
            box(
                (0.03 * cos(a), 0.03 * sin(a), -0.0063),
                (0.004, 0.0011, 0.00023),
                "ivory",
                0,
                knob,
                (0, 0, a),
            )
        for j in range(7):
            for k in range(2):
                x = 0.557 + k * 0.035
                yn = c + sign * (0.249 + j * 0.025)
                box((x, yn, 0.852), (0.026, 0.021, 0.005), "ebony" if j != 1 else "red", 0.0023)
                box(
                    (x - 0.005, yn, 0.8547),
                    (0.0015, 0.011, 0.00055),
                    "ice" if j in [1, 3] and k == 1 else "alloy",
                    0.0002,
                )
                if k:
                    label(str(j + 1), (x + 0.021, yn, 0.8502), 0.006, "stone", (0, 0, -pi / 2))
        box((0.58, c + sign * 0.502, 0.8504), (0.118, 0.164, 0.0015), "fabric", 0.0005)
        for j in range(23):
            box((0.58, c + sign * (0.423 + j * 0.0072), 0.851), (0.118, 0.002, 0.002), "graphite", 0.00075)
        for j in [1, -1]:
            screw((0.524, c + sign * (0.501 + 0.079 * j), 0.8515), 0.0019, finish="steel")
    box((0.61, c, 0.38), (0.032, w - 0.16, 0.29), "walnut", 0.004)
    box((0.604, c, 0.095), (0.054, w - 0.169, 0.082), "black", 0.004)
    for j in (-1, 0, 1):
        box((0.534, c + 0.068 * j, 0.076), (0.15, 0.039, 0.025), "brass", 0.009, r=(0, 0.12, 0))


def booth():
    world("b5c9f2", 0.23)
    for j in range(40):
        box((0, (j - 20) * 0.16, -0.027), (8, 0.1592, 0.054), "smoked", 0.0005)
    # Felt walls and a slatted diffuser interleaved with warm practical lights.
    box((-1.82, 0.0, 1.6), (0.112, 6.41, 3.2), "fabric")
    for i in range(79):
        y0 = (i - 39) * 0.078
        x = -1.74 + 0.021 * cos(2.7 * i)
        box((x, y0, 1.52), (0.083, 0.045, 3.04), "panel", 0.003)
        if i % 13 == 1:
            box((x + 0.033, y0 + 0.039, 1.48), (0.017, 0.009, 2.68), "whiteLight", 0.003)
    for sign in (-1, 1):
        box((0.29, 2.68 * sign, 1.6), (4.56, 0.12, 3.2), "slate", 0.015)
        for k in range(7):
            xx = -1.42 + k * 0.496
            box((xx, 2.496 * sign, 1.35), (0.459, 0.13, 1.76), "fabric", 0.028)
            box((xx, 2.491 * sign, 0.42), (0.456, 0.157, 0.051), "oak", 0.003)
        x = -0.49
        yy = 1.504 * sign
        cyl((x, yy, 0.057), 0.131, 0.034, "black", 0.004)
        cyl((x, yy, 0.56), 0.018, 0.993, "graphite", 0.001)
        box((x, yy, 1.067), (0.228, 0.237, 0.017), "graphite", 0.005)
        box((x, yy, 1.234), (0.228, 0.203, 0.326), "dark", 0.021)
        for z, s in [(1.182, 0.073), (1.319, 0.03)]:
            cyl((x + 0.114, yy, z), s, 0.019, "black", 0.004, r=Y)
            ring((x + 0.122, yy, z), s * 0.852, 0.004, "graphite", None, Y)
            ball((x + 0.122, yy, z), (0.012, s * 0.68, s * 0.68), "G1dark")
        ball((x + 0.115, yy, 1.082), 0.0036, "pilot")
        plant((-1.076, sign * 0.92, 0.0), 1.82, "slate", 61 + sign)
        cyl((-1.048, sign * 0.92, 0.208), 0.173, 0.396, "slate", 0.021)
        mat("globe", "ffd69c", 0.44, 0, 0, 5.0)
        x = 0.37
        y0 = sign * 1.944
        cyl((x, y0, 0.071), 0.191, 0.032, "graphite", 0.007)
        cyl((x, y0, 0.771), 0.009, 1.50, "brass", 0.002)
        ball((x, y0, 1.53), 0.124, "globe")
        area((x, y0, 1.53), (0.2, 0, 1.0), 16.0, 0.43, "ffab65", 0.81)
    area((1.14, -1.18, 2.39), (0.09, 0.03, 0.86), 68, 1.43, "ffebd0", 1.18)
    area((-0.88, 0.89, 1.61), (0.05, 0.00, 1.0), 64, 0.52, "ffd099", 1.44)
    area((0.96, 1.34, 1.86), (0.29, -0.11, 1.0), 39, 0.58, "bfdcff", 1.44)
    area((0.41, 0.015, 2.46), (0.38, 0, 0.884), 28, 1.64, "fff4e2", 0.21)
    area((-0.77, -0.97, 1.43), (0.05, 0.0, 1.07), 27, 0.43, "b8d9f7", 1.66)
    area((-0.56, 0.0, 0.71), (-1.83, 0, 1.39), 46, 0.21, "ffa462", 2.77)


def build(rig):
    g1(rig)
    hands(rig)
    board(rig)
    booth()


def shot(rig, mode=-1):
    f = rig.tick
    r = rig.take == "encore"
    if mode < 0:
        cuts = (
            [(71, 0), (140, 3), (199, 2), (268, 1), (335, 4), (396, 5), (472, 6), (536, 0)]
            if r
            else [(56, 6), (122, 2), (186, 1), (254, 4), (306, 5), (367, 0)]
        )
        mode = next(m for end, m in cuts if f < end)
    if mode in (3, 4):
        key = "digit7" if mode == 3 else "digit2"
        idx = rig.names.index(key) - 1
        points = rig.rows[max(0, f - 13) : f + 14, idx, :3]
        x0, cy, _ = np.mean(points, axis=0)
    if mode == 0:
        camera((1.143, -1.215, 1.52), (0.179, 0, 1.023), 41.5, (0.117, -0.069, 1.024), 4.3)
    elif mode == 1:
        camera((0.758, -0.508, 1.025), (0.302, -0.025, 0.874), 39, (0.388, -0.109, 0.862), 11.0)
    elif mode == 2:
        camera((-0.434, -0.16, 2.063), (0.278, 0, 0.876), 51, (0.421, 0.02, 0.851), 5.8)
    elif mode == 3:
        camera((x0 + 0.475, cy - 0.213, 1.171), (x0 + 0.004, cy, 0.878), 64, (x0 + 0.033, cy, 0.865), 9.6)
    elif mode == 4:
        camera((x0 + 0.43, cy + 0.212, 1.121), (x0 + 0.012, cy, 0.879), 65, (x0 + 0.029, cy, 0.863), 10.0)
    elif mode == 5:
        camera((0.303, -0.0002, 2.203), (0.397, 0, 0.82), 58, (0.399, 0, 0.869), 5.0)
    elif mode == 6:
        camera((1.766, 0.36, 1.391), (0.175, 0, 1.014), 41.5, (0.171, 0.031, 1.00), 4.9)
    elif mode == 7:
        camera((1.005, 0.533, 1.33), (0.124, 0.014, 1.154), 48, (0.05, 0, 1.193), 5.0)
