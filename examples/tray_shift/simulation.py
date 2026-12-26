"""A matched, contact-driven tray experiment. Positions in metres and time in seconds."""

from __future__ import annotations

import math
from hashlib import sha256
from pathlib import Path
from xml.etree import ElementTree as ET

import mujoco as mj
import numpy as np

from playground import workbench
from playground.common import box, elem, s, xml_model

X = 0.405
START = np.array([0.315, -0.105, 0.267])
HOVER = np.array([X, 0.0, 0.216])
PICK = 0.087
FPS = 25
DECISION = 48
HOLD = 181
END = 250


def scene(arm: str, assets: Path, *, display=False):
    """Load a full arm. Replace only the example workpieces and add the tray fixture."""
    if arm == "panda":
        root = ET.parse(assets / "panda.xml").getroot()
        meshdir = assets / "assets"
        root.remove(root.find("keyframe"))
        node = root.find("worldbody")
        hand = node.find(".//body[@name='hand']")
        elem(hand, "site", name="pinch", pos=[0, 0, workbench.TCP_LENGTH], size=0.001)
        for g in hand.iter("geom"):
            if "collision" in g.get("class", ""):
                g.attrib.update(friction="1.7 .006 .0002", condim="4", solref=".006 1")
    elif arm == "rebot":
        root = ET.parse(assets / "mjcf/rebotarm_b601_colored.xml").getroot()
        meshdir = assets / "meshes"
        node = root.find("worldbody")
        for part in list(node):
            if part.get("name") != "base_link":
                node.remove(part)
        # Scope the upstream visual-only collision defaults to the robot.
        defaults = root.find("default")
        robot = ET.SubElement(defaults, "default", {"class": "rebot"})
        for part in list(defaults):
            if part is robot:
                continue
            defaults.remove(part)
            robot.append(part)
        node.find("body[@name='base_link']").set("childclass", "rebot")
        # A fixed riser keeps the vertical reach within the fourth joint's limits.
        node.find("body[@name='base_link']").set("pos", "0 0 .12")
        elem(
            node,
            "geom",
            type="cylinder",
            name="riser",
            pos=[0, 0, 0.06],
            size=[0.082, 0.06],
            rgba=[0.24, 0.25, 0.28, 1],
            contype=1,
            conaffinity=1,
        )
        # The supplied tcp site is on the palm. Aim 17 mm behind the tips instead.
        hand = node.find(".//body[@name='end_link']")
        elem(hand, "site", name="pinch", pos=[-0.017, 0, 0], size=0.001)
        hand.find("site[@name='tcp']").set("rgba", "0 0 0 0")
        # The official coloured XML has no actuators. Use bounded simulation servos.
        act = elem(root, "actuator")
        for i, (kp, kv, limit) in enumerate(
            ((950, 58, 28), (1200, 79, 30), (980, 48, 27), (500, 20, 14), (240, 7, 7), (200, 5, 6)), 1
        ):
            elem(
                act,
                "position",
                joint=f"joint{i}",
                kp=kp,
                kv=kv,
                forcelimited=True,
                forcerange=[-limit, limit],
            )
        for side in ("left", "right"):
            elem(
                act,
                "position",
                joint="finger_" + side,
                kp=1350,
                kv=13,
                forcelimited=True,
                forcerange=[-15, 15],
            )
    else:
        raise ValueError(arm)
    root.find("compiler").set("meshdir", str(meshdir.resolve()))
    root.find("option").attrib.update(
        timestep=".001", cone="elliptic", impratio="9", integrator="implicitfast", noslip_iterations="0"
    )
    box(node, [0.24, 0.0, -0.025], [1.04, 0.92, 0.05], "ada698", solid=True, name="desk")
    box(node, [X, 0.0, 0.0105], [0.174, 0.26, 0.021], "3f505c", solid=True, name="slide_base")
    workbench.vessel(node)
    node.find("body[@name='tray']").set("pos", s([X, 0.0, 0.025]))
    node.find("body[@name='cup']").set("pos", s([X, 0.0, 0.0725]))
    # Replace the old solid mug collider with an open wall. Keep the three-piece
    # handle, bottom and 24 visible ceramic panels from the shared workstation.
    cup = node.find("body[@name='cup']")
    cup.remove(cup.find("geom[@name='mug']"))
    surface = dict(
        contype="1",
        conaffinity="1",
        condim="6",
        solref=".006 1",
        solimp=".94 .99 .001",
        priority="2",
        friction="1.65 .007 .00015",
    )
    walls = [g for g in cup.findall("geom") if g.get("type") == "box" and g.get("euler")]
    if len(walls) != 48:
        raise RuntimeError("Expected the 24 pairs of cup panels and lip trim")
    for i, g in enumerate(walls):
        a = math.tau * (i // 2) / 24
        r = 0.0285
        if i % 2:
            g.set("pos", s([r * math.cos(a), r * math.sin(a), 0.0428]))
            g.set("size", s([0.00155, 0.00394, 0.0017]))
        else:
            g.set("pos", s([r * math.cos(a), r * math.sin(a), 0.0]))
            g.set("size", s([0.0015, 0.00395, 0.0445]))
            g.attrib.update(mass=str(0.077 / 24), **surface)
    elem(
        cup,
        "geom",
        type="cylinder",
        name="foot",
        size=[0.0275, 0.0035],
        pos=[0, 0, -0.041],
        mass=0.02,
        rgba=[0.12, 0.4, 0.5, 1],
        **surface,
    )
    elem(
        node,
        "camera",
        name="bench",
        pos=[1.13, -1.42, 0.814],
        xyaxes=[1.39, 0.96, 0, -0.16, 0.23, 0.96],
        fovy=32,
    )
    elem(node, "light", pos=[0.75, -0.35, 1.6], dir=[-0.3, 0.3, -1])
    if display:
        from .display import decorate

        decorate(root)
    return xml_model(root)


def scan(m, d):
    """One line of top-down range measurements. The tray constrains motion to Y."""
    hit = np.empty(1, np.int32)
    down = np.array([0.0, 0.0, -1.0])
    heights = []
    for y in np.linspace(-0.085, 0.085, 341):
        distance = mj.mj_ray(m, d, np.array([X, y, 0.154]), down, None, 1, -1, hit)
        if 0 <= distance < 0.07:
            heights.append(y)
    if not 6 <= len(heights) <= 24 or not 0.057 <= heights[-1] - heights[0] <= 0.064:
        raise RuntimeError(f"Interrupted cup scan ({len(heights)} returns)")
    return float((heights[0] + heights[-1]) / 2)


class Drive:
    """Solve in scratch memory. Only setpoints and gravity compensation drive the live arm."""

    def __init__(self, m, arm):
        self.panda = arm == "panda"
        self.m = m
        self.scratch = mj.MjData(m)
        self.jac = np.zeros((6, m.nv))
        self.site = m.site("pinch").id
        if self.panda:
            self.rot = workbench.DOWN
            self.q = np.array([0.0, -0.36, 0.0, -2.21, 0.0, 1.85, math.pi / 4])
        else:
            self.rot = np.array([[0.0, 0.0, 1.0], [0.0, 1.0, 0.0], [-1.0, 0.0, 0.0]])
            self.q = np.array([0.0, -1.7, -1.4, 1.2, 0.0, 0.0])
        self.n = len(self.q)
        self.limits = m.jnt_range[: self.n].T
        self.solve(START, 100)

    def solve(self, point, its=6):
        d, m = self.scratch, self.m
        for _ in range(its):
            d.qpos[: self.n] = self.q
            mj.mj_kinematics(m, d)
            mj.mj_comPos(m, d)
            # Sites are normally updated by mj_fwdPosition. Compute this one directly.
            bid = m.site_bodyid[self.site]
            rot = d.xmat[bid].reshape(3, 3)
            pos = d.xpos[bid] + rot @ m.site_pos[self.site]
            a = self.rot @ rot.T
            error = np.array(
                [*(point - pos), (a[2, 1] - a[1, 2]) / 2, (a[0, 2] - a[2, 0]) / 2, (a[1, 0] - a[0, 1]) / 2]
            )
            if error @ error < 1e-12:
                return
            mj.mj_jac(m, d, self.jac[:3], self.jac[3:], pos, bid)
            j = self.jac[:, : self.n]
            dq = j.T @ np.linalg.solve(j @ j.T + np.eye(6) * 0.0002, error)
            self.q = np.clip(
                self.q + np.clip(dq, -0.14, 0.14), self.limits[0] + 0.001, self.limits[1] - 0.001
            )
        if np.linalg.norm(error) > 0.001:
            raise ValueError(f"Unreachable target {point}, joint angles {self.q}, error {error}")

    def command(self, d, point, opening):
        self.solve(point)
        d.ctrl[: self.n] = self.q
        if self.panda:
            d.ctrl[7] = 255 * opening
        else:
            gap = 0.015 + opening * 0.03
            d.ctrl[6:] = (gap, -gap)

    def reset(self):
        d = mj.MjData(self.m)
        d.qpos[: self.n] = self.q
        d.qpos[self.n : self.n + 2] = [0.04, 0.04] if self.panda else [0.045, -0.045]
        self.command(d, START, 1.0)
        mj.mj_forward(self.m, d)
        return d


def smooth(x):
    x = min(1.0, max(0.0, x))
    return x**3 * (10 + x * (-15 + 6 * x))


def path(y):
    """Knots are (time, x, y, z, normalized opening). Commands only vary in Y."""
    return [
        (0.0, *START, 1.0),
        (1.24, *HOVER, 1.0),
        (1.92, *HOVER, 1.0),
        (2.48, X, y, 0.19, 1.0),
        (3.4, X, y, PICK, 1.0),
        (3.68, X, y, PICK, 1.0),
        (4.16, X, y, PICK, 0.0),
        (4.44, X, y, PICK, 0.0),
        (5.36, X, y, 0.235, 0.0),
        (6.6, 0.39, -0.217, 0.235, 0.0),
        (7.28, 0.39, -0.217, 0.235, 0.0),
        (8.44, 0.39, -0.217, 0.0665, 0.0),
        (8.68, 0.39, -0.217, 0.0665, 0.0),
        (9.0, 0.39, -0.217, 0.0665, 1.0),
        (9.16, 0.39, -0.217, 0.0665, 1.0),
        (10.04, 0.39, -0.217, 0.213, 1.0),
    ]


def advance(m, d, drive, points, shift):
    # 250 Hz setpoints, 1 kHz integration and 25 Hz samples for the camera.
    tray = m.joint("tray_y")
    for _ in range(10):
        t = d.time + 0.004
        a, b = next((a, b) for a, b in zip(points, points[1:]) if t <= b[0] + 1e-9)
        w = smooth((t - a[0]) / (b[0] - a[0]))
        xyzg = np.array(a[1:]) * (1 - w) + np.array(b[1:]) * w
        drive.command(d, xyzg[:3], xyzg[3])
        target = shift * smooth((t - 1.14) / 0.52)
        d.qfrc_applied[tray.dofadr[0]] = (
            1600 * (target - d.qpos[tray.qposadr[0]]) - 42 * d.qvel[tray.dofadr[0]]
        )
        d.qfrc_applied[: drive.n] = d.qfrc_bias[: drive.n]
        mj.mj_step(m, d, nstep=4)
    mj.mj_forward(m, d)


def sample(m, d, fingers):
    cup = m.body("cup").id
    coaster = m.geom("coaster").id
    touching = set()
    support = 0.0
    wrench = np.zeros(6)
    for index, contact in enumerate(d.contact):
        a, b = m.geom_bodyid[contact.geom]
        if cup not in (a, b) or contact.efc_address < 0:
            continue
        mj.mj_contactForce(m, d, index, wrench)
        if wrench[0] > 0.01:
            touching.update({a, b} & fingers)
            if coaster in contact.geom:
                support += float(wrench[0])
    body = d.body("cup")
    return dict(
        pose=np.hstack((d.xpos[1:], d.xquat[1:])).ravel().tolist(),
        t=round(d.time, 6),
        cup=body.xpos.tolist(),
        hand=d.site("pinch").xpos.tolist(),
        tilt=math.degrees(math.acos(np.clip(body.xmat[8], -1.0, 1.0))),
        contacts=len(touching),
        coaster_n=round(support, 5),
        qpos=d.qpos.tolist(),
    )


def run(m, arm, shift=0.034):
    """Fork both controllers from the same complete integration and IK state."""
    if not -0.034 <= shift <= 0.034:
        raise ValueError("tray travel must be within +/-34 mm")
    drive = Drive(m, arm)
    d = drive.reset()
    finger_names = (
        ("left_finger", "right_finger") if drive.panda else ("finger_left_link", "finger_right_link")
    )
    fingers = {m.body(name).id for name in finger_names}
    initial_y = scan(m, d)
    prefix = [sample(m, d, fingers)]
    for _ in range(DECISION):
        advance(m, d, drive, path(0.0), shift)
        prefix.append(sample(m, d, fingers))
    mode = mj.mjtState.mjSTATE_INTEGRATION
    state = np.empty(mj.mj_stateSize(m, mode))
    mj.mj_getState(m, d, state, mode)
    q = drive.q.copy()
    out = {}
    for method in ("reuse", "rescan"):
        other = mj.MjData(m)
        mj.mj_setState(m, other, state, mode)
        drive.q = q.copy()
        initial = np.empty_like(state)
        mj.mj_getState(m, other, initial, mode)
        if state.tobytes() != initial.tobytes():
            raise RuntimeError("The checkpoint did not restore exactly")
        mj.mj_forward(m, other)
        y = initial_y if method == "reuse" else scan(m, other)
        points = path(y)
        rows = list(prefix)
        for _ in range(END - DECISION):
            advance(m, other, drive, points, shift)
            rows.append(sample(m, other, fingers))
        if not math.isclose(other.time, END / FPS, abs_tol=1e-8) or np.any(other.warning.number):
            raise RuntimeError("MuJoCo reported an integration problem")
        held = all(
            row["contacts"] == 2 and row["cup"][2] > 0.17 and row["tilt"] < 15
            for row in rows[HOLD - FPS : HOLD + 1]
        )
        placed = all(
            row["contacts"] == 0
            and row["coaster_n"] > 0.1
            and row["tilt"] < 8
            and np.linalg.norm(np.array(row["cup"]) - [0.39, -0.217, 0.0505]) < 0.015
            for row in rows[-13:]
        )
        out[method] = dict(
            start=sha256(initial.tobytes() + q.tobytes()).hexdigest(),
            target_mm=round(y * 1000, 2) or 0.0,
            held=held,
            placed=placed,
            peak_lift_mm=round(1000 * (max(r["cup"][2] for r in rows) - prefix[-1]["cup"][2]), 2),
            frames=rows,
        )
    return out
