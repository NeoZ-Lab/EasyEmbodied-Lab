"""Physical beam, rotating bar, pendulum and passive trolley for the advanced cup."""
from __future__ import annotations

from copy import deepcopy
import math
from xml.etree.ElementTree import Element

import numpy as np

from ..cart import cart
from ..common import body, box, cyl, elem, shape
from easyembodied.games.courses import HZ, WIDTH

RIGS = ("rotor", "bridge", "pendulum", "cargo")
HALF_SPAN = 1.28
BOB = 1.42
ARM = 1.20
DOCK = 1.30


def floor(world, course, lane):
    """Leave real holes in the deck between the two ends of each bridge."""
    start = -2.
    gaps = [(s.x-HALF_SPAN, s.x+HALF_SPAN) for s in course.stages if s.kind == "bridge"]
    for end, right in gaps + [(course.length+2., 0.)]:
        box(world, [(start+end)/2, lane, -.09], [end-start, WIDTH, .18], "d9e7ea", solid=True)
        start = right


def rig(world, motors, stage, lane, key, robot, rename):
    kind, x = stage.kind, stage.x
    if kind == "cargo":
        # Reuse Studio's four wheels and push bar. Replace its free joint with a
        # longitudinal guide and hard stops. No actuator drives this load.
        temp = Element("worldbody")
        cart(temp)
        load = rename(deepcopy(temp.find("body")), key)
        load.set("pos", f"{x} {lane} -.00015")
        load.remove(load.find("freejoint"))
        elem(load, "joint", name=key, type="slide", axis=[1, 0, 0], range=[0., 1.45],
             limited=True, damping=4., frictionloss=1.1, solreflimit=[.012, 1.])
        world.append(load)
        return
    if kind == "bridge":
        for side, (y, width) in zip((1, -1), stage.bridge):
            if side == stage.side:
                part = body(world, key, [x, lane+y, -.065])
                elem(part, "joint", name=key, type="slide", axis=[0, 1, 0], damping=9.)
                box(part, [0., 0., 0.], [2*HALF_SPAN-.004, width, .13], "ff993d",
                    solid=True, mass=35., name=key)
            else:
                box(world, [x, lane+y, -.065], [2*HALF_SPAN, width, .13], "2167aa", solid=True)
        kp, kd = 4500., 570.
    elif kind == "rotor":
        z = .55 if robot == "g1" else .255
        cyl(world, [x, lane, z/2], .125, z, "213b54", solid=True)
        part = body(world, key, [x, lane, z])
        elem(part, "joint", name=key, type="hinge", axis=[0, 0, 1], damping=.4)
        box(part, [ARM/2, 0., .095], [ARM, .155, .17], "f96742", mass=1.8,
            solid=True, name=key, solref=[.035, 1.])
        kp, kd = 110., 15.
    else:
        part = body(world, key, [x, lane, 1.72], gravcomp=1.)
        elem(part, "joint", name=key, type="hinge", axis=[1, 0, 0], damping=.55)
        cyl(part, [0., 0., -.68], .044, 1.36, "284966", solid=True, mass=.4, name=key+"rod")
        shape(part, "sphere", [0., 0., -BOB], [.28], "ffaf28", solid=True,
              mass=3., name=key, solref=[.035, 1.])
        kp, kd = 430., 59.
    elem(motors, "position", name=key, joint=key, kp=kp, kv=kd)


class Obstacle:
    def __init__(self, m, d, stage, j, i, phase, robot):
        key = f"o{j}_{i}_"
        self.stage, self.j, self.i = stage, j, i
        self.value = d.joint(key).qpos
        self.speed = d.joint(key).qvel
        self.phase = phase
        self.kind = stage.kind
        self.human = robot == "g1"
        self.wind = stage.wind * (1.1 if self.human else 1.)
        self.docked = None
        self.touched = set()
        self.colliders = []
        if self.kind == "cargo":
            self.bar = m.geom(key+"push_bar").id
            self.hands = [m.body(f"r{i}_{s}_wrist_roll_rubber_hand").id for s in ("left", "right")]
        else:
            self.omega = math.tau/stage.period
            self.motor = d.actuator(key).ctrl
            self.control(0)
            self.value[0] = self.motor[0]
            if self.kind != "bridge":
                self.colliders = [m.geom(key).id]
                if self.kind == "pendulum":
                    self.colliders.append(m.geom(key+"rod").id)

    def control(self, tick):
        if self.kind == "cargo":
            return
        if self.kind == "rotor":
            self.motor[0] = self.phase + self.stage.side * self.omega * tick/HZ
        else:
            amplitude = (.12 if self.human else .22) if self.kind == "bridge" else .87
            self.motor[0] = amplitude * math.sin(self.phase + self.omega * tick/HZ)

    def touch(self, body_id, emit):
        if body_id in self.hands:
            side = self.hands.index(body_id)
            if side not in self.touched:
                emit("grip", lane=self.i, stage=self.j, side=side)
                self.touched.add(side)

    def measure(self, tick, emit):
        if self.docked is None and len(self.touched) == 2 and self.value[0] >= DOCK:
            self.docked = tick
            emit("dock", lane=self.i, stage=self.j, displacement=round(float(self.value[0]), 4))

    def tip(self, dt=0.):
        # Use the measured joint state, never a later frame of the motor or the race seed.
        q, v = float(self.value[0]), float(self.speed[0])
        if self.kind == "rotor":
            angle = q + dt*self.stage.side*self.omega
            return ARM*math.sin(angle), ARM*v*math.cos(angle)
        angle = q*math.cos(dt*self.omega) + v/self.omega*math.sin(dt*self.omega)
        return BOB*math.sin(angle), BOB*v*math.cos(angle)

    def view(self):
        q, v = round(float(self.value[0]), 3), round(float(self.speed[0]), 3)
        if self.kind == "cargo":
            return dict(cart_m=q, goal_m=DOCK, hands=sorted(self.touched), docked=self.docked is not None)
        if self.kind == "bridge":
            return dict(moving="left" if self.stage.side > 0 else "right", slide=q, wind_N=self.wind,
                        slide_v=v, period=self.stage.period, widths=[w for _,w in self.stage.bridge])
        y, vy = self.tip()
        return dict(tip_y=round(y, 2), tip_v=round(vy, 2), angle=q, omega=v, period=self.stage.period)


def navigate(r, rig, tick, distance, y, choice, speed):
    stage = rig.stage
    if rig.kind == "cargo":
        return push(r, rig, tick, distance, y, choice, speed)
    side = 1 if choice % 2 == 0 else -1
    slot = choice % 2
    targets = np.array(stage.targets())
    limit = speed
    if rig.kind == "bridge":
        if distance < 2.24:
            r.locked = r.skill.route
        moving = 0 if stage.side > 0 else 1
        targets[moving, 1] += rig.value[0] + .34*rig.speed[0]
        if distance > 1.61 and abs(targets[slot, 1]-y) > (.18 if moving == slot else .22):
            limit = max(0., (distance-1.86)*2.5)
    else:
        rotor = rig.kind == "rotor"
        stop = 1.73 if rotor else .96
        if distance < stop+.58:
            r.locked = r.skill.route
        if distance > stop-.27 and r.launched != r.stage:
            # The safe route waits for an opening. Rush keeps the same alignment
            # controller and removes only the interlock on the moving obstacle.
            samples = (1.85, 2.4, 3., 3.6, 4.25, 4.94) if rotor else (.52, 1.1, 1.7, 2.25, 2.59)
            if speed > .8:
                samples = [dt*.74 for dt in samples]
            unsafe = choice < 2 and any(side*rig.tip(dt)[0] > (.62 if rotor else .36) for dt in samples)
            if side*y < .76 or unsafe:
                limit = max(0., (distance-stop)*2.5)
            elif distance <= stop+.10:
                r.launched = r.stage
    vx, vy = r._drive(targets, slot, speed)
    if vx > limit+.01:
        r.row["brake_ticks"] += 1
    return min(vx, limit), vy


def push(r, rig, tick, distance, y, choice, speed):
    """Reach the rail car, push it with both hands, retract and pass on the chosen side."""
    x = rig.stage.x + rig.value[0]
    if distance < 1.95:
        r.locked = r.skill.route
    reach = rig.docked is None and distance < 1.84
    r.extension = min(1., max(0., r.extension + (.032 if reach else -.038)))
    a = r.extension
    for start, sign in ((1, 1), (6, -1)):
        r.walker.arms[start:start+5] = [-.91*a, sign*(.07+.09*a), 0., .86*a, 0.]
    if rig.docked is not None:
        if tick-rig.docked < 600:
            return -.25, 0.
        vx, vy = r._drive(rig.stage.targets(), choice, speed)
        if distance+rig.value[0] > .57 and (1 if choice == 0 else -1)*y < .72:
            vx = 0.
        return vx, vy
    vx, vy = r._drive(((x, 0.), (x, 0.)), 0, speed)
    if distance+rig.value[0] < 1.6:
        vx = min(vx, .42 if speed < .8 else .53)
        if abs(y) > .105:
            vx = min(vx, max(0., (distance+rig.value[0]-1.2)*2.5))
    return vx, vy
