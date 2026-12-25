"""G1 hand stations. Only the matching hand, in contact at threshold, can unlock a lane."""
from __future__ import annotations

import math

import numpy as np

from easyembodied.games.courses import WIDTH, HZ
from ..common import body, box, cyl, elem, blend


def station(world, motors, stage, lane, key):
    shutter = body(world, key, [stage.x, lane, 0.], gravcomp=1.)
    elem(shutter, "joint", name=key+"lift", type="slide", axis=[0, 0, 1],
         range=[0, 2.], limited=True, damping=9.)
    box(shutter, [.16, 0., .72], [.095, WIDTH, 1.44], "36598b", mass=6., solid=True)
    elem(motors, "position", name=key+"drive", joint=key+"lift", kp=422., kv=82.,
         forcelimited=True, forcerange=[-162., 162.])
    for side, y in enumerate(stage.handles):
        handle = key + str(side)
        if stage.kind == "lever":
            lever = body(shutter, handle, [.025, y, .67], gravcomp=1.)
            elem(lever, "joint", name=handle, type="hinge", axis=[0, 1, 0],
                 range=[0., .64], limited=True, stiffness=.55, damping=.055)
            box(lever, [0., 0., .14], [.025, .042, .27], "dfeae7")
            box(lever, [0., 0., .29], [.05, .22, .185], "ff933c",
                solid=True, mass=.11, name=handle)
        else:
            plunger = body(shutter, handle, [0., y, .952], gravcomp=1.)
            elem(plunger, "joint", name=handle, type="slide", axis=[1, 0, 0],
                 range=[0., .055], limited=True, stiffness=110., damping=2., frictionloss=.1)
            cyl(plunger, [.021, 0., 0.], .119, .042, "ff933c", name=handle,
                euler=[0., math.pi/2, 0.], mass=.067, solid=True, friction=[.32, .003, .0001])


class Station:
    """Each opening has its own physical obstruction and two independently sensed controls."""

    def __init__(self, m, d, j, i, stage):
        key = f"h{j}_{i}_"
        self.j, self.i, self.kind = j, i, stage.kind
        self.lift = d.joint(key+"lift").qpos
        self.motor = d.actuator(key+"drive").ctrl
        self.travel = [d.joint(key+str(k)).qpos for k in range(2)]
        self.hands = [m.body(f"r{i}_{side}_wrist_roll_rubber_hand").id for side in ("left", "right")]
        self.faces = [m.geom(key+str(k)).id for k in range(2)]
        self.used = set()
        self.first = 0 if stage.side > 0 else 1
        self.wrong = 0
        self.blocked_until = 0
        self.unlock = None

    def touch(self, t, side, contact_body, emit):
        value = float(self.travel[side][0])
        lever = self.kind == "lever"
        if (self.unlock is not None or side in self.used or t < self.blocked_until or contact_body != self.hands[side]
                or value < (.12 if lever else .009)):
            return
        if self.kind == "code" and not self.used and side != self.first:
            self.wrong += 1
            self.blocked_until = t + 1800
            emit("wrong", lane=self.i, stage=self.j, side=side)
            return
        self.used.add(side)
        emit("hand", lane=self.i, stage=self.j, side=side, operation=self.kind,
             amount=round(math.degrees(value) if lever else value * 1000, 2),
             unit="deg" if lever else "mm")
        if self.kind not in ("dual", "code") or len(self.used) == 2:
            self.unlock = t

    def control(self, t, emit):
        if self.unlock is not None and not self.motor[0] and t - self.unlock >= 900:
            self.motor[0] = 2.
            emit("unlock", lane=self.i, stage=self.j)

    def frame(self):
        return [round(float(p[0]), 4) for p in [self.lift, *self.travel]]


class Reach:
    """Approach under gait control, move one or both arms, retract, recheck and retry."""

    def __init__(self):
        self.start = None
        self.attempt = 0
        self.settled = 0
        self.sides = ()

    def plan(self, r, tick, distance, y, choice, speed):
        dock = r.world.stations[r.stage, r.lane]
        walker = r.walker
        if self.start is not None:
            age = (tick - self.start) / HZ
            for k, side in enumerate(self.sides):
                delay = .96 * k if self.sequence else 0.
                a = blend((age-delay)/.60) * (1. - blend((age-delay-.92)/.62))
                start = 1 if side == 0 else 6
                sign = 1 if side == 0 else -1
                walker.arms[start:start+5] = [-1.155*a, sign*(.07+.026*a), 0., 1.12*a, 0.]
            if age > 1.56 + (.96 if self.sequence and len(self.sides) > 1 else 0):
                self.start = None
                self.settled = 0
            return 0., 0.
        if dock.unlock is not None:
            if dock.lift[0] < 1.60:
                return 0., 0.
            return r._drive(((r.obstacle.x + 1., 0.),) * 2, 0, speed)
        targets = np.array(r.obstacle.targets())
        # Close the gap slightly on a retry. Contact, not a timed gesture, releases the gate.
        targets[:, 0] += min(.063, .021*self.attempt)
        gx, gy = targets[choice]
        vx, vy = r._drive(targets, choice, .48 if distance < 1.1 else speed)
        close = (abs(r.obstacle.x - distance - gx) < .052 and abs(y-gy) < .065
                 and abs(walker.heading) < .135 and np.linalg.norm(r.velocity[:2]) < .26)
        self.settled = self.settled + 1 if close else 0
        if self.settled >= 5:
            self.start = tick
            self.attempt += 1
            self.sequence = r.skill.route == "sequence" or dock.kind == "code"
            order = (1, 0) if r.skill.route == "right_first" else (0, 1)
            self.sides = ([i for i in order if i not in dock.used]
                          if dock.kind in ("dual", "code") else [choice])
            return 0., 0.
        return vx-.055, vy
