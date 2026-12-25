"""Robot-local state. The referee alone owns progress, reset and finish decisions."""
from __future__ import annotations

import math

import numpy as np

from easyembodied.games.courses import BOOST, HANDS, HARD, HZ, RATE
from easyembodied.games.skills import HOLD, menu
from ..relay import drive
from .gait import G1, Go2
from .hands import Reach
from .navigation import Sensors, TEXT, camera, vla
from .obstacles import RIGS, navigate
from .world import centre


class Racer:
    def __init__(self, world, course, index, count):
        self.world, self.course = world, course
        self.lane = index
        self.base = centre(index, count)
        self.prefix = f"r{index}_"
        self.g1 = world.robot == "g1"
        self.walker = self.new_walker()
        self.reach = Reach()
        self.extension = 0.
        self.sensors = Sensors(course.length, 0.)
        self.stage = self.restarts = self.resume = self.stalled = 0
        self.burst_end = 0
        self.finish = self.locked = self.row = None
        self.skill = HOLD
        self.selected_at = -1
        self.launched = -1

    def new_walker(self):
        return (G1 if self.g1 else Go2)(
            self.world.robot, self.world.m, self.world.d, self.prefix)

    def finish_control(self):
        if self.g1:
            self.walker.time += 1. / RATE
            self.walker.infer()

    @property
    def pose(self):
        return self.walker.d.qpos

    @property
    def velocity(self):
        return self.walker.d.qvel

    @property
    def position(self):
        return np.array([self.pose[0], self.pose[1] - self.base])

    @property
    def obstacle(self):
        return self.course.stages[self.stage]

    def view(self, tick, rivals):
        x, y = self.sensors.map.mean[:2]
        stage = self.obstacle
        routes = (self.locked,) if self.locked else stage.routes
        obs = dict(robot=self.world.robot, t=tick/HZ, x=round(float(x), 2), y=round(float(y), 2),
                   vx=round(float(self.velocity[0]), 2), vy=round(float(self.velocity[1]), 2),
                   yaw=round(self.walker.heading, 3), landmarks=len(self.sensors.map.ids),
                   stage=stage.kind, distance=round(float(stage.x-x), 2),
                   remaining=round(float(self.course.length-x), 2), routes=list(routes),
                   boost=not self.burst_end, boost_s=max(0., (self.burst_end-tick)/HZ),
                   stall_s=round(self.stalled/HZ, 1), wait_s=max(0., (self.resume-tick)/HZ),
                   rivals_xy=rivals, last=self.row["command"] if self.row else None)
        if self.course.key in HARD:
            obs.update(checkpoint=self.stage, resets=self.restarts,
                       last_dx=self.row["dx"] if self.row else 0.)
        if stage.kind == "gate":
            gate = self.world.gates[self.stage]
            obs.update(pad_xy=[round(stage.pad, 2), stage.side], open=gate.open, rising=gate.rising,
                       open_s=max(0., (gate.until-tick)/HZ), hold_s=stage.hold)
            if gate.open or gate.rising or x > stage.x:
                obs["routes"] = ["draft"]
        elif stage.kind in HANDS:
            dock = self.world.stations[self.stage, self.lane]
            if stage.kind == "code":
                obs.update(order="LR" if stage.side > 0 else "RL", wrong=dock.wrong)
            obs.update(touched=sorted(dock.used), unlocked=dock.unlock is not None,
                       reaching=self.reach.start is not None, attempts=self.reach.attempt)
        elif stage.kind in RIGS:
            obs.update(self.world.obstacles[self.stage, self.lane].view())
        elif stage.kind == "wave":
            y, speed = stage.wave(self.world.phases[self.stage], tick/HZ)
            obs.update(bar_y=round(y, 2), bar_v=round(speed, 2), period=stage.period)
        elif stage.kind == "fork":
            obs.update(island_y=stage.side, left_width=round(1.17-stage.side, 2),
                       right_width=round(1.17+stage.side, 2))
        return obs

    def accept(self, tick, obs, vote, emit):
        choices = menu(obs)
        pick = vote.get("pick")
        valid = vote["status"] == "ok" and type(pick) is int and 0 <= pick < len(choices)
        self.skill = choices[pick] if valid else HOLD
        self.selected_at = self.stage
        if self.skill.boost:
            self.burst_end = tick + BOOST
            emit("boost", lane=self.lane)
        if not valid:
            emit("miss", lane=self.lane, status=vote["status"])
        self.row = dict(tick=tick, lane=self.lane, view=obs, menu=[s.label() for s in choices],
                        **vote, command=self.skill.label(), start_x=float(self.pose[0]),
                        brake_ticks=0, controls=0, command_sum=np.zeros(3))
        return self.row

    def close_row(self):
        row = self.row
        row["dx"] = round(float(self.pose[0])-row.pop("start_x"), 4)
        row["mean_cmd"] = (row.pop("command_sum") / max(1, row["controls"])).round(4).tolist()

    def _drive(self, targets, choice, speed):
        """Both drivers produce forward/lateral velocity targets in compass coordinates."""
        if self.skill.driver == "vla":
            image = camera(np.asarray(targets) - self.position)
            vx, vy = vla(image, TEXT[choice])
            return min(speed, vx), vy
        return drive(self.sensors.map.mean[:2], 0., np.asarray(targets[choice]), speed)[:2]

    def command(self, tick):
        if self.finish is not None or tick < self.resume or self.skill == HOLD:
            return np.zeros(3)
        stage = self.obstacle
        x, y = self.sensors.map.mean[:2]
        distance = stage.x - x
        speed = .85 if tick < self.burst_end else .60
        route = self.skill.route
        limit = speed
        if self.selected_at != self.stage:
            # Run out of the previous obstacle, without selecting a new route between ballots.
            targets = ((stage.x, 0.), (stage.x, 0.))
            choice = 0
            if stage.kind != "finish":
                stop = 2.10 if stage.kind in ("rotor", "bridge") else 1.5
                limit = max(0., min(speed, (distance-stop)*2.5))
        else:
            targets = stage.targets()
            choice = stage.routes.index(route)
            if stage.kind in ("fork", "wave"):
                if distance < 1.45:
                    self.locked = route
                side = 1 if route == "left" else -1
                if stage.kind == "fork":
                    if distance > 0. and side * (y-stage.side) < .56:
                        limit = min(speed, max(0., (distance-.97)*2.5))
                elif distance > .62:
                    # Extrapolate the visible oscillator, never inspect a future world state.
                    bar, velocity = stage.wave(self.world.phases[self.stage], tick/HZ)
                    omega = math.tau / stage.period
                    offsets = [bar*math.cos(omega*dt) + velocity/omega*math.sin(omega*dt)
                               for dt in (.4, .95, 1.5, 1.95 if speed < .8 else 1.55)]
                    if side*y < .74 or max(side*v for v in offsets) > .22:
                        limit = min(speed, max(0., (distance-.82)*2.5))
            elif stage.kind == "gate":
                gate = self.world.gates[self.stage]
                if gate.open or gate.rising or distance <= 0:
                    choice = 1
                if choice == 1 and not gate.open and distance > 0:
                    limit = min(speed, max(0., (distance-.79)*2.5))
        if stage.kind in RIGS and self.selected_at == self.stage:
            vx, vy = navigate(self, self.world.obstacles[self.stage, self.lane],
                              tick, distance, y, choice, speed)
        elif stage.kind in HANDS and self.selected_at == self.stage:
            if distance < 1.45 and stage.kind != "code":
                self.locked = route
            vx, vy = self.reach.plan(self, tick, distance, y, choice, speed)
        else:
            vx, vy = self._drive(targets, choice, speed)
        if vx > limit + .01:
            self.row["brake_ticks"] += 1
        vx = min(vx, limit)
        yaw = self.walker.heading
        c, s = math.cos(yaw), math.sin(yaw)
        return np.array([vx*c + vy*s, -vx*s + vy*c, min(.87, max(-.87, -2.53*yaw))])

    def control(self, tick):
        cmd = self.command(tick)
        self.walker.command_step(cmd)
        if self.finish is None:
            self.row["controls"] += 1
            self.row["command_sum"] += self.walker.command
            self.stalled = self.stalled + HZ // RATE if abs(self.velocity[0]) < .10 else 0

    def reset(self, tick):
        start = self.course.stages[self.stage-1].clear + .12 if self.stage else 0.
        self.pose[:7] = [start, self.base, .793 if self.g1 else .33, 1., 0., 0., 0.]
        self.velocity[:] = 0.
        self.world.d.qacc_warmstart[self.walker.v:self.walker.v+(29 if self.g1 else 18)] = 0.
        self.walker = self.new_walker()
        self.reach = Reach()
        self.extension = 0.
        self.sensors = Sensors(self.course.length, start)
        self.locked = None
        self.launched = -1
        self.restarts += 1
        self.resume = tick + 2 * HZ
