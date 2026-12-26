"""Cooperative robot crossing in an industrial test hall."""

from math import cos, pi, sin

from .atelier import (
    NX,
    YZ,
    X,
    Y,
    area,
    box,
    camera,
    cord,
    cyl,
    label,
    mat,
    mats,
    obj,
    ring,
    screw,
    surface,
    world,
)
from .props import window
from .unit import camera_lens, g1

Y0 = 1.68
BAY = 3.11


def floor():
    mat("yellow", "f6ba24", 0.385, 0.12)
    mat("paintA", "e1ebea", 0.53)
    mat("paintB", "41c4b5", 0.48)
    mat("pavement", "636d73", 0.395, 0.04, grain=("4d585d", "7a8789", (2.05, 2.1, 2.99), 0.13, 0.0015))
    mat("edge", "3c464e", 0.48, 0.125)
    box((2.0, 0, -0.11), (22, 20, 0.20), "dark")
    for i in range(-4, 9):
        for j in range(-4, 6):
            box((i * 1.592, j * 1.592 - 0.02, -0.038), (1.589, 1.589, 0.076), "pavement", 0.001)
    for y, c in ((0, "paintA"), (Y0, "paintB")):
        for sign in [-1, 1]:
            box((2.74, y + 0.577 * sign, 0.00025), (9.18, 0.021, 0.00045), c)
            box((2.74, y + 0.608 * sign, 0.00024), (9.18, 0.005, 0.00045), c)
            for j in range(17):
                x = -1 + j * 0.468
                box((x, y + 0.536 * sign, 0.0004), (0.012, 0.06, 0.00076), c)
        for x in (-0.693, 0.592, 2.201, 3.98, 4.616):
            for sign in [-1, 1]:
                box(
                    (x, y + 0.092 * sign, 0.00026),
                    (0.244, 0.034, 0.00049),
                    c,
                    0,
                    None,
                    (0, 0, -sign * 0.692),
                )
        for x in (0.0, 5.58):
            for rad in (0.395, 0.424):
                ring((x, y, 0.00032), rad, 0.00252, c, n=112)
            for j in range(4):
                a = pi * 0.5 * j
                box(
                    (x + 0.41 * cos(a), y + 0.41 * sin(a), 0.00038),
                    (0.125, 0.027, 0.00069),
                    c,
                    0,
                    None,
                    (0, 0, a),
                )
        label("G1" if y == 0 else "Go2", (-0.339, y - 0.404, 0.00064), 0.142, c, face="Black")
    for i in range(-6, 13):
        box((0.57 * i, 0.84, 0.00033), (0.246, 0.024, 0.00052), "paintA")
    for x in (2.81, 3.41):
        box((x, 0.84, 0.00034), (0.041, 3.182, 0.00056), "yellow")


def stripe(p, w, h, s, par):
    direction = -1 if s == 1 else 1
    mesh = surface(
        "chevron",
        [
            (0, -w * 0.5, -h * 0.5),
            (0, w * 0.5, -h * 0.5),
            (0, w * 0.5 + direction * h * 0.37, h * 0.5),
            (0, -w * 0.5 + direction * h * 0.37, h * 0.5),
        ],
        [(0, 1, 2, 3)],
        "yellow",
        smooth=False,
    )
    obj("chevron", mesh, p, parent=par)


def barrier(rig):
    for side in (-1, 1):
        y0 = 0.84 + side * 1.63
        box((BAY, y0, 1.628), (0.165, 0.152, 3.256), "edge", 0.007)
        box((BAY, y0, 0.071), (0.319, 0.313, 0.142), "graphite", 0.009)
        for dx in [-0.128, 0.128]:
            for dy in [-0.107, 0.107]:
                screw((BAY + dx, y0 + dy, 0.144), 0.013, finish="nickel")
        for k in (-1, 1):
            box((BAY + 0.069 * k, y0, 0.626), (0.042, 0.164, 1.119), "yellow", 0.005)
            for z in [0.245, 0.436, 0.833, 1.024]:
                box((BAY + 0.091 * k, y0, z), (0.002, 0.157, 0.064), "dark", 0.001)
            box((BAY + 0.046 * k, y0 - side * 0.075, 1.649), (0.021, 0.021, 3.107), "nickel", 0.004)
            for z in [0.614, 1.88, 2.617]:
                for j in [-1, 1]:
                    screw((BAY + 0.083 * k, y0 + j * 0.05, z), 0.011, None, (0, k * pi / 2, 0))
        for z in (0.53, 1.2, 2.02):
            box((BAY - 0.085, y0, z), (0.059, 0.188, 0.103), "graphite", 0.007)
            box((BAY - 0.117, y0, z), (0.008, 0.085, 0.016), "dark", 0.002)
        box((BAY - 0.141, y0, 2.46), (0.127, 0.18, 0.252), "alloy", 0.008)
        box((BAY - 0.207, y0, 2.46), (0.022, 0.142, 0.213), "black", 0.007)
        cord(
            [
                (BAY + 0.09, y0, 2.96),
                (BAY + 0.142, y0, 2.91),
                (BAY + 0.124, y0, 2.61),
                (BAY + 0.088, y0, 2.5),
            ],
            0.009,
            "rubber",
        )
    for sign in (-1, 1):
        box((BAY + sign * 0.133, 0.84, 2.192), (0.078, 3.434, 0.159), "graphite", 0.0074)
        box((BAY + sign * 0.167, 0.84, 2.273), (0.017, 3.38, 0.011), "alloy", 0.002)
        for y0 in (0.0, Y0):
            label(
                "A   /   G1" if y0 == 0 else "B   /   Go2",
                (BAY + sign * 0.173, y0, 2.19),
                0.088,
                "ivory",
                YZ if sign > 0 else NX,
                face="Black",
            )
    box((BAY, 0.84, 3.27), (0.249, 3.487, 0.187), "edge", 0.009)
    box((BAY, 0.84, 3.39), (0.213, 1.472, 0.152), "alloy", 0.009)
    for j in range(19):
        box((BAY - 0.112, 0.612 + j * 0.04, 3.39), (0.006, 0.019, 0.104), "dark", 0.003)
    lift = rig.b["roller"]
    for j, z in enumerate([0.081, 0.511, 1.066]):
        box(
            (0, 0, z),
            (0.082, 3.073, 0.108 if not j else 0.068),
            "graphite" if not j else "alloy",
            0.005,
            lift,
        )
    box((0, 0, 0.023), (0.077, 3.077, 0.044), "rubber", 0.006, lift)
    for sx in (-1, 1):
        for j in range(17):
            stripe((sx * 0.04125, (j - 8) * 0.176, 0.081), 0.092, 0.104, sx, lift)
        for j in (-1, 1):
            box((0.042 * sx, 1.36 * j, 1.061), (0.003, 0.236, 0.047), "red", 0.0014, lift)
            screw((sx * 0.043, 1.447 * j, 0.081), 0.010, lift, (0, sx * pi / 2, 0))
    for j in range(-4, 5):
        box((0, 0.38 * j, 0.589), (0.077, 0.021, 1.046), "steel", 0.003, lift)
    for j in range(-24, 25):
        box((0, 0.061 * j, 0.586), (0.008, 0.005, 0.92), "edge", 0.001, lift)
    for j in range(14):
        box((0.001, 0, 0.16 + j * 0.066), (0.006, 3.05, 0.005), "edge", 0.001, lift)
    for sign in (-1, 1):
        box((0, sign * 1.524, 0.566), (0.066, 0.048, 1.121), "graphite", 0.004, lift)
    box((0, 0, 1.106), (0.071, 3.073, 0.039), "yellow", 0.004, lift)
    # A pressure platform. Only its top and edge move with the twelve millimetre stroke.
    base = rig.b["treadle"]
    box((1.42, Y0, 0.00016), (1.074, 1.035, 0.001), "dark", 0.0004)
    for k in [-1, 1]:
        box((1.42 + 0.509 * k, Y0, 0.004), (0.009, 0.986, 0.008), "nickel", 0.002)
        box((1.42, Y0 + 0.492 * k, 0.004), (1.028, 0.008, 0.008), "steel", 0.002)
        for y in [-0.411, 0.411]:
            cyl((1.42 + 0.428 * k, Y0 + y, 0.004), 0.041, 0.008, "rubber", 0.002, n=24)
    box((0, 0, 0), (1.004, 0.973, 0.006), "graphite", 0.002, base)
    box((0, 0, 0.0024), (0.942, 0.911, 0.0012), "rubber", 0.00045, base)
    for k in range(-15, 16):
        box((0.029 * k, 0, 0.003), (0.012, 0.849, 0.0009), "rubber", 0.00042, base)
    ring((0, 0, 0.0031), 0.198, 0.0024, "paintB", base)
    for j in range(2):
        box((0, 0, 0.0038), (0.152, 0.019, 0.0009), "paintB", 0.0004, base, (0, 0, j * pi / 2))
    for sign in [-1, 1]:
        box((0, sign * 0.46, 0.0033), (0.976, 0.016, 0.001), "yellow", 0.00043, base)
        box((0.474 * sign, 0, 0.0033), (0.017, 0.938, 0.001), "yellow", 0.00043, base)
        for k in range(8):
            box(
                (-0.376 + 0.106 * k, 0.401 * sign, 0.00353),
                (0.033, 0.071, 0.0011),
                "alloy",
                0.0004,
                base,
                (0, 0, 0.426),
            )
        for j in (-1, 1):
            screw((0.45 * j, sign * 0.432, 0.0032), 0.009, base)

    def indicator(p, d, h, fn):
        o = box(p, d, "graphite", min(d) * 0.44, h)
        o.material_slots[0].link = "OBJECT"

        def display(r):
            o.material_slots[0].material = mats[fn(r.event["relay"])]

        rig.dynamic.append(display)

    for s in [-1, 1]:
        indicator(
            (1.42, Y0 + s * 0.5, 0.002),
            (0.914, 0.012, 0.004),
            None,
            lambda d: "pilot" if d["pad"] else "amber",
        )
        indicator(
            (BAY - 0.224, 0.84 + s * 1.63, 2.46),
            (0.024, 0.107, 0.079),
            None,
            lambda d: "pilot" if d["high"] else "alert",
        )
        indicator(
            (BAY, 0.84 + s * 1.716, 1.656),
            (0.073, 0.034, 0.488),
            None,
            lambda d: "pilot" if d["high"] else "alert",
        )
        for y in (0.0, Y0):
            indicator(
                (BAY + 0.176 * s, y, 2.13),
                (0.014, 0.901, 0.009),
                None,
                lambda d: "pilot" if d["high"] else "alert",
            )
    h = rig.b["station"]
    box((0.151, 0, 0.56), (0.185, 0.69, 1.12), "alloy", 0.012, h)
    box((0.144, 0, 0.052), (0.23, 0.77, 0.104), "graphite", 0.008, h)
    box((0.054, 0, 0.631), (0.018, 0.574, 0.914), "dark", 0.004, h)
    box((0.039, 0, 0.62), (0.022, 0.49, 0.222), "black", 0.004, h)
    box((0.027, 0, 0.62), (0.004, 0.46, 0.193), "tinted", 0.002, h)
    label("GATE    02", (0.024, 0, 0.654), 0.051, "ivory", NX, h, face="Black")
    indicator((0.023, 0, 0.574), (0.003, 0.315, 0.014), h, lambda d: "pilot" if d["latched"] else "amber")
    for z in (0.167, 0.786, 1.064):
        for j in [-1, 1]:
            screw((0.045, 0.248 * j, z), 0.009, h, (0, -pi / 2, 0))
    box((0.142, 0, 1.14), (0.25, 0.72, 0.044), "saffron", 0.005, h)
    cyl((0.046, 0, 0.952), 0.134, 0.028, "steel", 0.006, h, Y)
    h = rig.b["plunger"]
    cyl((0.021, 0, 0), 0.122, 0.042, "yellow", 0.01, h, Y)
    cyl((0.002, 0, 0), 0.098, 0.009, "apricot", 0.004, h, Y)
    ring((-0.002, 0, 0), 0.081, 0.0034, "ivory", h, Y)
    label("PUSH", (-0.0037, 0, 0), 0.036, "ivory", NX, h, face="Black")


def hall():
    world("ddecff", 0.465)
    backing = box((2.6, 4.47, 2.56), (14.2, 0.24, 5.24), "paint")
    backing.visible_shadow = False
    box((2.6, -4.92, 2.56), (14.2, 0.24, 5.24), "plaster")
    for sign in (-1, 1):
        y0 = 4.2 if sign == 1 else -4.65
        for i in range(5):
            xx = -3.6 + i * 2.9
            box((xx, y0, 2.326), (0.179, 0.244, 4.68), "edge", 0.012)
            box((xx, y0 - 0.126 * sign, 0.494), (0.187, 0.031, 0.988), "yellow", 0.004)
            if sign == 1:
                window((xx + 1.452, y0 + 0.065, 2.935), 2.69, 1.754, 4, pi / 2)
            else:
                window((xx + 1.452, y0 - 0.065, 2.932), 2.69, 1.773, 4, -pi / 2)
        box((2.141, y0, 0.603), (14, 0.135, 1.206), "edge", 0.006)
        box((2.141, y0 - 0.068 * sign, 1.176), (14, 0.016, 0.036), "yellow", 0.004)
        for z in [1.41, 1.523, 4.15]:
            cyl((2.58, y0 - sign * 0.131, z), 0.025, 13.0, "steel", 0.001, None, Y, n=18)
        for i in range(3):
            x = 0.39 + i * 2.813
            box((x, sign * 1.472, 3.84), (2.2, 0.173, 0.097), "dark", 0.01)
            box((x, sign * 1.472, 3.78), (2.097, 0.117, 0.023), "tube", 0.005)
    for x in (-3.98, 8.71):
        box((x, 0.2, 2.45), (0.223, 11.0, 5.0), "plaster")
        for i in range(9):
            y0 = -4 + i * 1.16
            box((x + (0.131 if x < 0 else -0.131), y0, 1.424), (0.061, 1.115, 2.436), "edge", 0.007)
            for j in range(12):
                box(
                    (x + (0.169 if x < 0 else -0.169), y0, 0.392 + j * 0.17),
                    (0.025, 1.07, 0.053),
                    "steel",
                    0.003,
                )
    box((2.63, 0, 4.76), (14, 11, 0.22), "slate")
    for j in range(6):
        x = -3.42 + j * 2.07
        box((x, 0.0, 4.487), (0.118, 9.01, 0.252), "graphite", 0.007)
        box((x, 0.0, 4.356), (0.268, 9.01, 0.022), "steel", 0.004)
    for j in range(7):
        x = -0.42 + j * 1.109
        z = 0.416 if j % 3 else 0.585
        box((x, 3.023, z / 2), (1.045, 0.414, z), "graphite", 0.009)
        box((x, 3.023, z + 0.027), (1.065, 0.429, 0.054), "oak", 0.007)
        for k in range(2):
            box((x - 0.26 + k * 0.52, 2.812, z * 0.52), (0.51, 0.025, z - 0.038), "satin", 0.005)
            box((x - 0.26 + k * 0.52, 2.791, z - 0.07), (0.248, 0.035, 0.024), "nickel", 0.006)
            label(str(2 * j + k + 1).zfill(2), (x - 0.43 + k * 0.52, 2.797, z * 0.66), 0.058, "chalk", X)
        if j in (0, 3, 5):
            for i in range(2):
                box((x + 0.178, 3.01, z + 0.141 + i * 0.18), (0.451, 0.357, 0.171), "indigo", 0.019)
                box((x + 0.178, 3.01, z + 0.215 + i * 0.18), (0.459, 0.368, 0.024), "graphite", 0.009)
                box((x + 0.178, 2.83, z + 0.141 + i * 0.18), (0.152, 0.006, 0.058), "ivory", 0.002)
    for k in [-1, 1]:
        area(
            (1.906, 3.852 * k, 2.973), (2.161, 0.70, 0.75), 478 if k == 1 else 260, 6.337, "d3e7ff", 1.469
        )
    area((2.781, 1.31, 4.21), (2.78, 0.711, 0.39), 157, 5.908, "fff2db", 1.423)
    area((6.54, -1.496, 2.613), (3.211, 0.669, 0.87), 244, 1.56, "ffe7c5", 1.43)
    area((5.4, 7.0, 5.22), (2.0, 0.2, 0.0), 3.45, 0.091, "fff0dd", typ="SUN")


def build(rig):
    g1(rig)
    h = rig.b["base_link"]
    camera_lens(h, (0.327, 0, 0.021), 0.010, Y)
    for j in (-1, 1):
        box((0.308, j * 0.029, 0.032), (0.012, 0.024, 0.004), "ice", 0.001, h, (0, 0.05, -0.123 * j))
    floor()
    barrier(rig)
    hall()


def shot(rig, mode=-1):
    f = rig.tick
    if mode < 0:
        mode = next(
            m
            for end, m in [
                (44, 0),
                (81, 1),
                (115, 2),
                (153, 3),
                (188, 1),
                (230, 4),
                (273, 5),
                (316, 6),
                (348, 7),
                (382, 8),
                (999, 9),
            ]
            if f < end
        )
    u = min(1.0, max(0.0, (f - 78) / 73))
    u = u * u * (3 - 2 * u)
    if mode == 0:
        camera((2.847, -2.926, 1.491), (0.39, 0.755, 0.616), 41, (0.272, 0.556, 0.704), 5.6)
    elif mode == 1:
        camera((2.441, 0.702, 0.575), (1.279, 1.677, 0.258), 38, (1.349, 1.68, 0.228), 6.2)
    elif mode == 2:
        camera((-0.893 + 0.52 * u, -3.782, 1.674), (1.96, 0.827, 0.91), 32.3, (1.42, 0.42, 0.806), 8.0)
    elif mode == 3:
        camera((-0.893 + 0.52 * u, -3.782, 1.674), (1.96, 0.827, 0.91), 32.3, (2.275, 0.721, 1.02), 7.6)
    elif mode == 4:
        camera((5.718, -1.46, 1.064), (2.414, 0.663, 0.667), 31, (2.691, 0.37, 0.865), 6.3)
    elif mode == 5:
        camera((5.948, 2.564, 1.054), (3.39, 0.81, 0.525), 28.3, (3.345, 1.191, 0.603), 7.2)
    elif mode == 6:
        camera((6.418, -3.533, 1.589), (4.136, 0.714, 0.691), 36, (4.431, 0.484, 0.722), 6.1)
    elif mode == 7:
        camera((4.22, -2.49, 1.328), (5.609, 0.288, 0.653), 30.0, (5.477, 0.002, 0.754), 6.2)
    elif mode == 8:
        camera((5.427, -0.717, 1.182), (5.926, -0.121, 0.961), 50, (6.017, -0.134, 0.948), 8.4)
    elif mode == 9:
        camera((4.205, -3.803, 1.937), (4.872, 0.806, 0.832), 32.0, (5.679, 0.421, 0.774), 6.5)
