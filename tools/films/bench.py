"""Tabletop test station for the two-arm comparison and the original Panda run."""

from math import cos, pi, sin, tau

from .atelier import Ry, X, ball, box, camera, cord, cyl, label, lathe, mat, ring, screw
from .props import plant, room


def ceramic(parent):
    mat("celadon", "087f83", 0.192, 0.06, 0.37, grain=("076768", "359f9e", (48, 48, 37), 0.031, 0.0001))
    mat("creamware", "f4ede0", 0.157, 0.06, 0.37)
    h = parent
    lathe(
        (0, 0, 0),
        [
            (0.022, -0.04445),
            (0.025, -0.04445),
            (0.0258, -0.0431),
            (0.0286, -0.0422),
            (0.0296, -0.0408),
            (0.030, -0.037),
            (0.030, 0.0388),
            (0.02999, 0.0406),
            (0.02996, 0.0425),
        ],
        "celadon",
        h,
        n=128,
    )
    lathe(
        (0, 0, 0),
        [
            (0.02996, 0.04248),
            (0.02991, 0.0436),
            (0.0292, 0.04431),
            (0.0282, 0.0445),
            (0.0274, 0.04415),
            (0.0268, 0.04315),
            (0.0267, 0.042),
            (0.0267, -0.032),
            (0.025, -0.0351),
            (0.022, -0.037),
            (0.015, -0.0372),
            (0.0001, -0.0372),
        ],
        "creamware",
        h,
        n=128,
    )
    for z in (0.036, 0.038, -0.038):
        ring((0, 0, z), 0.02997, 0.00031, "bronze", h, n=104)
    cyl((0, 0, -0.0436), 0.023, 0.0011, "creamware", 0.0004, h)
    # The handle follows the original three-piece solid contact outline.
    cord(
        [
            (0.02996, 0, 0.0225),
            (0.039, 0, 0.023),
            (0.051, 0, 0.020),
            (0.054, 0, 0.010),
            (0.054, 0, -0.006),
            (0.050, 0, -0.0195),
            (0.038, 0, -0.023),
            (0.02996, 0, -0.0225),
        ],
        0.00445,
        "celadon",
        h,
    )
    for z in (-0.022, 0.022):
        ball((0.03074, 0, z), (0.00365, 0.00588, 0.0061), "celadon", h)
    # Glazed maker's mark.
    for j in [-1, 0, 1]:
        a = -pi * 0.5 + j * 0.125
        box(
            (0.03002 * cos(a), 0.03002 * sin(a), -0.014),
            (0.00006, 0.00155, 0.0058 if j == 0 else 0.0033),
            "creamware",
            0.00002,
            h,
            (0, 0, a),
        )
    return h


def coaster():
    for z, r, d, m in [
        (0.001, 0.083, 0.002, "rubber"),
        (0.0034, 0.082, 0.003, "bronze"),
        (0.0047, 0.078, 0.0026, "cork"),
    ]:
        cyl((0.39, -0.217, z), r, d, m, 0.00063, n=112)
    for radius in [0.066, 0.067, 0.073]:
        ring((0.39, -0.217, 0.0061), radius, 0.00041, "smoked", n=100)


def foot(rebot):
    if rebot:
        cyl((0, 0, 0.06), 0.077, 0.117, "graphite", 0.004, n=96)
        for z in (0.014, 0.108):
            cyl((0, 0, z), 0.0774, 0.003, "nickel", 0.001, n=96)
        for i in range(20):
            a = tau * i / 20
            box(
                (0.077 * cos(a), 0.077 * sin(a), 0.059),
                (0.002, 0.002, 0.069),
                "steel",
                0.0007,
                r=(0, 0, a),
            )
        cyl((0, 0, 0.115), 0.082, 0.01, "alloy", 0.002, n=96)
        cyl((0, 0, 0.0055), 0.104, 0.011, "alloy", 0.001, n=96)
    else:
        cyl((0, 0, 0.0004), 0.128, 0.0008, "graphite", 0.0003, n=108)
        cyl((0, 0, 0.00092), 0.121, 0.0004, "nickel", 0.0001, n=100)
        ring((0, 0, 0.0012), 0.107, 0.00066, "dark", n=84)
    for i in range(8):
        a = tau * (i + 0.5) / 8
        r = 0.093 if rebot else 0.112
        z = 0.011 if rebot else 0.001
        cyl((r * cos(a), r * sin(a), z), 0.0061, 0.001, "graphite", 0.0002)
        screw((r * cos(a), r * sin(a), z + 0.0014), 0.0047)
    if not rebot:
        cyl((-0.066, -0.078, 0.0485), 0.0112, 0.026, "graphite", 0.002, None, X)
        cyl((-0.066, -0.092, 0.0485), 0.0105, 0.008, "nickel", 0.001, None, X)
        cyl((-0.066, -0.103, 0.0485), 0.0084, 0.016, "dark", 0.001, None, X)
        for j in range(4):
            ring((-0.066, -0.109 - 0.002 * j, 0.0485), 0.007, 0.0008, "rubber", None, X)
    for i in [-1, 1]:
        start = (
            [
                (-0.052, 0.023 * i, 0.145 if rebot else 0.046),
                (-0.111, 0.023 * i, 0.095 if rebot else 0.043),
                (-0.174, 0.042 * i, 0.021),
                (-0.219, 0.085 * i, 0.011),
            ]
            if i == 1 or rebot
            else [
                (-0.066, -0.107, 0.0485),
                (-0.066, -0.142, 0.044),
                (-0.084, -0.179, 0.02),
                (-0.152, -0.196, 0.008),
            ]
        )
        cord(
            start + [(-0.216, 0.211 * i, 0.011), (-0.158, 0.294 * i, 0.01), (-0.121, 0.317 * i, -0.052)],
            0.008 if i == 1 else 0.006,
            "rubber",
        )
        cyl((-0.121, 0.317 * i, 0.0015), 0.029, 0.003, "dark", 0.001)
        ring((-0.121, 0.317 * i, 0.003), 0.021, 0.0015, "nickel")


def tabletop(home):
    cx = 0.301 if home else 0.24
    size = (1.184, 1.116) if home else (1.04, 0.92)
    box((cx, 0, -0.023), (*size, 0.046), "maple", 0.006)
    box((cx, 0, -0.049), (*size, 0.006), "smoked", 0.002)
    box((cx, 0, -0.071), (size[0] - 0.024, size[1] - 0.024, 0.044), "graphite", 0.008)
    for sx in (-1, 1):
        for sy in (-1, 1):
            x = cx + sx * (size[0] * 0.5 - 0.065)
            y = sy * (size[1] * 0.5 - 0.065)
            box((x, y, -0.42), (0.079, 0.079, 0.658), "alloy", 0.003)
            box((x - 0.039, y, -0.417), (0.003, 0.008, 0.64), "black", 0.001)
            for i in range(2):
                px = x - 0.027 * i * sx
                cyl((px, y, 0.00012), 0.009, 0.0003, "nickel", 0.0001)
                screw((px, y, 0.00056), 0.0058, finish="steel")
        for k in range(2):
            box(
                (cx, sx * (size[1] / 2 - 0.021 - k * 0.007), 0.00007),
                (size[0] - 0.066, 0.002, 0.00012),
                "smoked",
                0.0,
            )
    if not home:
        box((0.405, 0, 0.008), (0.174, 0.26, 0.016), "graphite", 0.003)
        box((0.405, 0, 0.017), (0.168, 0.258, 0.008), "nickel", 0.001)
        for i in [-1, 1]:
            box((0.405 + 0.059 * i, 0, 0.021), (0.012, 0.256, 0.002), "steel", 0.0007)
            for j in [-1, 1]:
                screw((0.405 + 0.074 * i, j * 0.118, 0.021), 0.0032, finish="black")
                box((0.405 + 0.038 * i, j * 0.119, 0.021), (0.018, 0.004, 0.001), "saffron", 0.0002)
        for i in range(-12, 13):
            w = 0.026 if i % 5 == 0 else 0.014 if i % 2 == 0 else 0.009
            box((0.505 + w * 0.5, 0.01 * i, 0.000058), (w, 0.001, 0.000098), "dark", 0.0)
            if i % 5 == 0:
                label(str(i * 10), (0.546, 0.01 * i, 0.00013), 0.0071, "dark", Ry)
        for sy in [-1, 1]:
            for sx in [-1, 1]:
                for j in (0, 1):
                    box(
                        (0.405 + sx * 0.094, sy * 0.137, 0.00008),
                        (0.019, 0.0015, 0.0001),
                        "graphite",
                        0.0,
                        r=(0, 0, j * pi * 0.5),
                    )
        # Small safety stop outside the swept volume.
        box((0.637, 0.324, 0.029), (0.104, 0.112, 0.058), "graphite", 0.009)
        box((0.637, 0.324, 0.055), (0.105, 0.113, 0.019), "saffron", 0.004)
        cyl((0.637, 0.324, 0.069), 0.034, 0.012, "dark", 0.002)
        cyl((0.637, 0.324, 0.079), 0.017, 0.018, "black", 0.003)
        cyl((0.637, 0.324, 0.091), 0.032, 0.025, "red", 0.006, n=72)
        ring((0.637, 0.324, 0.1031), 0.021, 0.0007, "ivory")
        for sx in [-1, 1]:
            for sy in [-1, 1]:
                screw((0.637 + 0.043 * sx, 0.324 + sy * 0.047, 0.065), 0.003)
        cord(
            [(0.639, 0.376, 0.022), (0.635, 0.427, 0.025), (0.61, 0.476, 0.014), (0.61, 0.507, -0.16)],
            0.005,
            "rubber",
        )
    else:
        plant((-0.143, -0.396, 0), 0.68, "porcelain")
        for i, m in enumerate(["spruce", "slate", "chalk"]):
            box(
                (-0.119, 0.362, 0.016 + i * 0.033),
                (0.174, 0.192, 0.032),
                m,
                0.003,
                r=(0, 0, 0.04 - 0.085 * i),
            )
            box(
                (-0.117, 0.362, 0.016 + i * 0.033),
                (0.174, 0.189, 0.024),
                "paper",
                0.002,
                r=(0, 0, 0.04 - 0.085 * i),
            )


def slide(parent):
    box((0, 0, -0.0007), (0.158, 0.143, 0.0046), "steel", 0.0022, parent)
    box((0, 0, 0.00165), (0.157, 0.142, 0.0027), "slate", 0.0012, parent)
    for i in [-1, 1]:
        box((0, i * 0.065, 0.00305), (0.143, 0.002, 0.00012), "chalk", 0, parent)
        for j in [-1, 1]:
            screw((0.07 * i, 0.055 * j, 0.0028), 0.0026, parent, finish="nickel")
            box((0.077 * i, 0.045 * j, 0.00302), (0.002, 0.013, 0.00016), "saffron", 0, parent)
    for r in (0.046, 0.047):
        ring((0, 0, 0.003), r, 0.00025, "stone", parent)


def cupboard(rig):
    h = rig.b["cabinet_base"]
    x, y = 0.423, 0.008
    xx, yy = x + 0.202, y + 0.0925
    box((xx, yy, 0.011), (0.30, 0.42, 0.022), "oakY", 0.0035, h)
    box((xx + 0.139, yy, 0.105), (0.022, 0.423, 0.21), "oakZ", 0.0025, h)
    for sign in [-1, 1]:
        box((xx, yy + 0.211 * sign, 0.064), (0.295, 0.022, 0.128), "oak", 0.003, h)
        box((xx, yy + 0.211 * sign, 0.128), (0.289, 0.02, 0.0017), "bronze", 0.0006, h)
        for a in (-1, 1):
            screw(
                (xx + 0.112 * a, yy + 0.222 * sign, 0.027), 0.0035, h, X if sign == -1 else (-pi / 2, 0, 0)
            )
    box((x + 0.068, yy, 0.015), (0.038, 0.433, 0.012), "graphite", 0.002, h)
    for j in (-1, 1):
        box((x + 0.068 + 0.011 * j, yy, 0.021), (0.004, 0.425, 0.004), "nickel", 0.0014, h)
    box((x + 0.111, y, 0.082), (0.019, 0.179, 0.145), "spruce", 0.003, h)
    for j in range(13):
        box((x + 0.10, y + (j - 6) * 0.013, 0.083), (0.005, 0.009, 0.137), "teal", 0.002, h)
    for k, c in enumerate(["porcelain", "ink", "satin"]):
        xx0, yy0 = xx + 0.024, y + (k - 1) * 0.049
        cyl((xx0, yy0, 0.063), 0.021, 0.082, c, 0.004, h)
        cyl((xx0, yy0, 0.104), 0.0215, 0.009, "oak", 0.001, h)
        ring((xx0, yy0, 0.082), 0.021, 0.00065, "brass", h)
        cyl((xx0, yy0, 0.109), 0.008, 0.003, "brass", 0.001, h)
    d = rig.b["door_block"]
    box((0.067, 0, -0.071), (0.026, 0.181, 0.148), "spruce", 0.003, d)
    for j in range(-8, 9):
        box((0.054, 0.01 * j, -0.071), (0.004, 0.006, 0.136), "ink", 0.002, d)
    for j in [-1, 1]:
        box((0.052, 0.086 * j, -0.071), (0.005, 0.006, 0.146), "bronze", 0.002, d)
    box((0.035, 0, -0.026), (0.065, 0.025, 0.025), "steel", 0.004, d)
    box((0.0, 0, 0.005), (0.034, 0.024, 0.082), "bronze", 0.009, d)
    box((-0.016, 0, 0.005), (0.004, 0.016, 0.066), "smoked", 0.002, d)
    for k in [-1, 1]:
        screw((-0.018, 0, 0.005 + k * 0.026), 0.00254, d, (0, -pi / 2, 0), "steel")


def build(rig):
    home = rig.name == "home"
    rebot = rig.name == "rebot"
    mat("franka", "e7e9e9", 0.265, 0.15, 0.22)
    mat("pandaTrim", "bbbfbc", 0.31, 0.41)
    mat("b601", "696f77", 0.31, 0.67, 0.16)
    mat("seeed", "ffba0f", 0.285, 0.26, 0.21)
    mat("fluor", "6acbeb", 0.27, 0.32, 0.23, 0.37)
    panda = dict(off_white="pandaTrim", black="black", white="franka", light_blue="fluor", green="pilot")
    colors = dict(
        gripper_finger_black_mat="rubber",
        hardware_black_mat="graphite",
        gripper_rack_metal_mat="nickel",
        gripper_hardware_black_mat="black",
        matte_black_mat="dark",
        gripper_carriage_grey_mat="alloy",
        seeed_yellow_mat="seeed",
        silver_trim_mat="chrome",
        gripper_base_metal_mat="nickel",
        gripper_seeed_yellow_mat="seeed",
        anodized_grey_mat="b601",
    )
    for g in rig.geoms:
        if g["mesh"]:
            rig.mesh(g, (colors if rebot else panda)[g["mat"]])
    ceramic(rig.b["cup"])
    coaster()
    slide(rig.b["tray"])
    tabletop(home)
    foot(rebot)
    if home:
        cupboard(rig)
    room()


def paircam(rig, mode=0):
    r = rig.name == "rebot"
    if mode == 0:
        if r:
            camera((1.024, -1.126, 0.69), (0.218, -0.016, 0.258), 56, (0.20, -0.036, 0.31), 4.6)
        else:
            camera((1.078, -1.246, 0.78), (0.154, -0.028, 0.322), 53, (0.29, -0.006, 0.34), 4.8)
    elif mode == 1:
        camera((0.882, -0.293, 0.37), (0.404, 0.012, 0.13), 61, (0.405, 0.021, 0.118), 9.8)
    elif mode == 2:
        camera((0.983, -0.432, 0.347), (0.405, 0.022, 0.124), 72, (0.41, 0.026, 0.108), 11.5)
    elif mode == 3:
        camera((0.958, -0.781, 0.424), (0.392, -0.111, 0.182), 47, (0.39, -0.151, 0.148), 7.4)
    elif mode == 4:
        camera((0.882, -0.631, 0.306), (0.39, -0.214, 0.111), 70, (0.39, -0.212, 0.113), 10.0)
    elif mode == 5:
        camera((1.11, -0.628, 0.433), (0.356, -0.042, 0.168), 54, (0.415, 0.011, 0.158), 7.8)
    elif mode == 6:
        camera((0.964, -0.055, 0.255), (0.405, 0.015, 0.117), 62, (0.405, 0.02, 0.111), 12.0)
    elif mode == 7:
        camera((0.863, -0.105, 0.495), (0.408, 0.014, 0.096), 71, (0.405, 0.025, 0.098), 12.0)


def smooth(t):
    f = max(0, min(1, t))
    return f * f * (3 - 2 * f)


def shot(rig, mode=-1):
    f = rig.tick
    cup = rig.xyz("cup")
    if mode < 0:
        mode = next(
            m
            for t, m in [
                (41, 0),
                (108, 1),
                (154, 2),
                (205, 3),
                (250, 4),
                (337, 5),
                (393, 6),
                (441, 7),
                (510, 8),
                (576, 9),
                (639, 10),
                (999, 11),
            ]
            if f < t
        )
    if mode == 0:
        u = smooth(f / 54)
        camera(
            (-0.131 + 0.175 * u, -1.91 + 0.08 * u, 0.917),
            (0.24, 0.05, 0.321),
            39,
            (0.31, 0.05, 0.275),
            5.6,
        )
    elif mode == 1:
        camera((-0.024, -0.342, 0.484), (0.467, 0.121, 0.153), 46, (0.423, 0.091, 0.196), 9.6)
    elif mode == 2:
        camera((0.739, -1.09, 0.908), (0.314, 0.1, 0.263), 47, (0.45, 0.14, 0.29), 6.4)
    elif mode == 3:
        camera((0.082, 0.354, 0.553), (0.556, 0.20, 0.099), 51, (0.565, 0.21, 0.144), 9.0)
    elif mode == 4:
        camera((0.11, 0.448, 0.509), (0.588, 0.221, 0.095), 57, (0.576, 0.232, 0.122), 9.0)
    elif mode == 5:
        u = smooth((f - 256) / 57)
        camera((1.237, -0.645 - 0.1 * u, 0.842), (0.429, 0.104 - 0.225 * u, 0.272), 48, cup, 6.8)
    elif mode == 6:
        camera((0.859, -0.655, 0.414), (0.392, -0.212, 0.091), 53, (0.39, -0.217, 0.105), 8.5)
    elif mode == 7:
        camera((0.504, -1.412, 0.861), (0.267, 0.023, 0.263), 51, (0.469, 0.02, 0.224), 6.0)
    elif mode == 8:
        camera((-0.024, -0.421, 0.525), (0.467, 0.105, 0.138), 49, (0.435, 0.092, 0.194), 9.2)
    elif mode == 9:
        camera((0.005, -0.305, 0.795), (0.481, 0.021, 0.136), 56, (0.441, 0.091, 0.163), 10.0)
    elif mode == 10:
        camera((0.074, 0.662, 0.524), (0.443, 0.143, 0.169), 54, (0.433, 0.116, 0.176), 9.0)
    elif mode == 11:
        u = smooth((f - 635) / 66)
        camera(
            (-0.22 + 0.11 * u, -1.67 - 0.28 * u, 0.898),
            (0.268, 0.01, 0.303 + 0.018 * u),
            37,
            (0.31, 0.041, 0.26),
            6.2,
        )
