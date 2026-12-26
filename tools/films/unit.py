"""Visual meshes from the simulated links, plus studio-specific tool housings."""

from math import cos, pi, sin

from .atelier import X, Y, ball, box, cord, cyl, linkbox, mat, ring, screw


def motor_face(h, p, rad, r, color="graphite", detail=False):
    mount = cyl(p, rad, 0.0031, color, rad * 0.044, h, r, n=48)
    ring((0, 0, 0.00153), rad * 0.846, 0.00053, "nickel", mount, n=44)
    cyl((0, 0, 0.00165), rad * 0.74, 0.0012, "dark", 0.00052, mount)
    if detail:
        for k in range(6):
            a = k * pi / 3
            screw((rad * 0.60 * cos(a), rad * 0.60 * sin(a), 0.0023), rad * 0.062, mount, finish="steel")
        cyl((0, 0, 0.00227), rad * 0.31, 0.00065, "black", 0.00021, mount)
    return mount


def camera_lens(parent, p, size, r=Y):
    h = cyl(p, size, 0.003, "gap", 0.00065, parent, r)
    cyl((0, 0, 0.0019), size * 0.8, 0.0016, "steel", 0.00034, h)
    ball((0, 0, 0.0024), (size * 0.666, size * 0.666, 0.00091), "tinted", h)
    ball((0, 0, 0.00304), (size * 0.295, size * 0.295, 0.0005), "glass", h)
    return h


def g1(rig):
    mat("G1", "ccd1d5", 0.29, 0.645, 0.24)
    mat("G1trim", "9aa2ad", 0.32, 0.71, 0.15)
    mat("G1dark", "363d45", 0.286, 0.52, 0.21)
    mat("G1head", "141b23", 0.22, 0.40, 0.31)
    mat("sensor", "102434", 0.135, 0.42, 0.49)
    dog = dict(black="black", metal="nickel", gray="G1trim", white="pearl")
    for g in rig.geoms:
        name = g["mesh"]
        if not name:
            continue
        if g["mat"] in dog:
            rig.mesh(g, dog[g["mat"]])
            continue
        m = "G1" if g["rgba"][0] > 0.45 else "G1dark"
        if name == "head_link":
            m = "G1head"
        elif name == "logo_link":
            m = "black"
        elif name.endswith(("wrist_roll_rubber_hand", "ankle_roll_link")):
            m = "rubber"
        elif "waist" in name:
            m = "G1dark"
        elif name.endswith(("elbow_link", "shoulder_yaw_link", "hip_roll_link")):
            m = "G1trim"
        rig.mesh(g, m)
    h = rig.b["torso_link"]
    # Sensor fascia and metal trim fixed to the torso's original head shell.
    ball((0.005, 0, 0.392), (0.056, 0.059, 0.075), "G1head", h, n=64)
    ball((0.034, 0, 0.384), (0.026, 0.0472, 0.060), "glass", h, (0, -0.083, 0), n=64)
    box((0.054, 0, 0.397), (0.012, 0.071, 0.018), "tinted", 0.0058, h, (0, -0.115, 0))
    box((0.0602, 0, 0.397), (0.0016, 0.054, 0.0017), "ice", 0.0006, h, (0, -0.115, 0))
    head = box((0.054, 0, 0.364), (0.012, 0.078, 0.035), "black", 0.0055, h, (0, -0.111, 0))
    box((0.005, 0, 0), (0.0042, 0.076, 0.034), "sensor", 0.002, head)
    for j, y in enumerate((-0.027, -0.009, 0.009, 0.027)):
        camera_lens(head, (0.007, y, 0), 0.006 if j in (0, 3) else 0.0043)
    for j in [-1, 1]:
        for z in [-0.014, 0.014]:
            screw((0.0071, 0.035 * j, z), 0.00098, head, Y, "graphite")
    for i in range(5):
        box((0.0588, 0.006 * (i - 2), 0.334), (0.0016, 0.0021, 0.004), "graphite", 0.0007, h)
    for sign in [-1, 1]:
        s = "left" if sign > 0 else "right"
        # The lateral sensor rails follow the head rather than the scene camera.
        q = (-sign * pi / 2, 0, 0)
        cyl((0.002, 0.0590 * sign, 0.401), 0.0215, 0.022, "G1trim", 0.004, h, q)
        cyl((0.002, 0.0705 * sign, 0.401), 0.0205, 0.008, "G1dark", 0.001, h, q)
        mount = motor_face(h, (0.002, sign * 0.075, 0.401), 0.020, q, "graphite", True)
        ring((0, 0, 0.0022), 0.0128, 0.00064, "ice", mount, n=42)
        # Elbow caps and wrist strain relief.
        elbow = rig.b[s + "_elbow_link"]
        motor_face(elbow, (0, sign * 0.032, 0.0), 0.0205, q, "G1dark", True)
        for off, m in [(0.084, "graphite"), (0.092, "nickel")]:
            cyl((off, 0, 0), 0.029, 0.004, m, 0.0006, elbow, Y)
        shoulder = rig.b[s + "_shoulder_roll_link"]
        for x in (-0.020, 0.020):
            screw((x, sign * 0.033, -0.021), 0.0021, shoulder, q, "steel")
    return h


def hands(rig):
    for idx, side in enumerate(["left", "right"]):
        sign = 1 if idx == 0 else -1
        h = rig.b[side + "_wrist_roll_rubber_hand"]
        accent = "teal" if idx == 0 else "apricot"
        dy = sign * 0.01581
        # The two articulated five-finger tools have ten MCP and ten PIP joints.
        cyl((0.047, dy * 0.28, 0), 0.032, 0.091, "G1trim", 0.005, h, Y)
        box((0.052, dy * 0.45, 0.012), (0.079, 0.055, 0.038), "pearl", 0.009, h)
        for i, x in enumerate([0.007, 0.017, 0.075, 0.087, 0.10]):
            cyl(
                (x, dy * 0.44, 0),
                0.034 + i * 0.0009,
                0.008 if i < 4 else 0.013,
                ("graphite", "nickel", "graphite", accent, "black")[i],
                0.0015,
                h,
                Y,
            )
        cord(
            [
                (0.016, -0.018 * sign, 0.019),
                (0.053, -0.023 * sign, 0.024),
                (0.082, -0.029 * sign, 0.011),
                (0.099, -0.032 * sign, 0.004),
                (0.119, -0.03 * sign, 0.002),
            ],
            0.0035,
            "rubber",
            h,
        )
        for j in [-1, 1]:
            screw((0.055, dy * 0.45 + j * 0.018, 0.0313), 0.0027, h, finish="steel")
        box((0.14, dy, -0.002), (0.072, 0.111, 0.037), "graphite", 0.009, h)
        box((0.139, dy, 0.013), (0.069, 0.109, 0.025), "pearl", 0.008, h)
        box((0.136, dy, 0.025), (0.052, 0.071, 0.004), "G1dark", 0.002, h)
        for j in range(9):
            box((0.136, dy + (j - 4) * 0.006, 0.027), (0.034, 0.0023, 0.0015), "gap", 0.00072, h)
        box((0.113, dy, 0.026), (0.0025, 0.034, 0.0026), accent, 0.0009, h)
        for sz in [-1, 1]:
            for sx in [-1, 1]:
                screw((0.138 + sx * 0.022, dy + sz * 0.046, 0.02565), 0.0026, h, finish="steel")
        for j in range(5):
            u = j if sign == 1 else 4 - j
            k = idx * 5 + j
            off = (0.009, 0.001, -0.001, 0.002, 0.012)[u]
            length = 0.039 - off * 0.5
            z = 0.024 - off * 0.5
            y = dy + (0.047 - 0.0235 * j)
            cyl((0.168 + off, y, 0), 0.011, 0.021, "graphite", 0.0017, h, X)
            box((0.166 + off * 0.51, y, 0.002), (0.024 + off, 0.019, 0.026), "G1trim", 0.004, h)
            a = rig.b[f"finger{k}"]
            b = rig.b[f"digit{k}"]
            for seg, r in [(a, 0.0102), (b, 0.0094)]:
                cyl((0, 0, 0), r, 0.019, "graphite", 0.0017, seg, X, n=32)
                for ss in (-1, 1):
                    q = (-ss * pi / 2, 0, 0)
                    cyl((0, 0.0094 * ss, 0), r * 0.73, 0.0012, "nickel", 0.0005, seg, q, n=24)
                    screw((0, 0.0101 * ss, 0), 0.0035, seg, q, finish="steel")
            linkbox((0, 0, 0), (length, 0, 0.009), 0.0152, 0.014, "alloy", 0.0038, a)
            linkbox((0.003, 0, 0.006), (length - 0.004, 0, 0.015), 0.0168, 0.0068, "pearl", 0.003, a)
            linkbox((0.007, 0, 0.012), (length - 0.006, 0, 0.017), 0.0051, 0.0017, accent, 0.0007, a)
            cord(
                [(0.001, 0, -0.006), (0.008, 0, -0.01), (length - 0.005, 0, -0.004), (length, 0, 0.002)],
                0.0018,
                "rubber",
                a,
            )
            linkbox((0, 0, 0), (z, 0, -0.011), 0.0146, 0.013, "pearl", 0.004, b)
            cyl((z, 0, -0.011), 0.0083, 0.017, "nickel", 0.001, b, X, n=32)
            for ss in (-1, 1):
                screw((z, ss * 0.00855, -0.011), 0.003, b, (-ss * pi / 2, 0, 0), "graphite")
            linkbox((z, 0, -0.011), (z + 0.015, 0, -0.041), 0.0144, 0.0135, "alloy", 0.0043, b)
            linkbox((z + 0.004, 0, -0.018), (z + 0.014, 0, -0.038), 0.0146, 0.0142, "dark", 0.0044, b)
            ball((z + 0.015, 0, -0.041), 0.0084, "rubber", b)
            ring((z + 0.014, 0, -0.039), 0.0073, 0.00082, accent, b, (0, -0.47, 0), n=24)
