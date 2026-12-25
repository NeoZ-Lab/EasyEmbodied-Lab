"""Simultaneous start, fixed decision barriers and a physics-step finish judge."""
from __future__ import annotations

import mujoco as mj

from easyembodied.games.courses import HANDS, HZ, LIMIT, MAX_LANES, RATE, ROUND, WIDTH
from .hands import Reach
from .runner import Racer
from .world import World


class Match:
    def __init__(self, course, names, seed, record=True, robot=None):
        if not 2 <= len(names) <= MAX_LANES:
            raise ValueError(f"Select 2 to {MAX_LANES} racers")
        self.course, self.names, self.seed = course, names, seed
        robot = robot or course.robots[0]
        if robot not in course.robots:
            raise ValueError("This course requires G1 hands")
        self.world = World(course, len(names), seed, robot)
        self.substeps = (HZ // RATE) // self.world.dt
        self.robots = [Racer(self.world, course, i, len(names)) for i in range(len(names))]
        self.events, self.frames, self.decisions = [], [], []
        self.line = []
        self.tick = 0
        self.leader = None
        self.record = record
        for _ in range(RATE // 2):
            for r in self.robots:
                r.walker.command_step((0., 0., 0.))
            for _ in range(self.substeps):
                if robot == "g1":
                    for r in self.robots:
                        r.walker.torques()
                mj.mj_step(self.world.m, self.world.d)
            for r in self.robots:
                r.finish_control()
        for r in self.robots:
            r.pose[:2] = [0., r.base]
        mj.mj_forward(self.world.m, self.world.d)
        self.emit("start")
        self.snapshot()

    def emit(self, kind, **fields):
        self.events.append(dict(tick=self.tick, kind=kind, **fields))

    def snapshot(self):
        if self.record:
            lifts = [round(float(g.lift[0]), 4) for g in self.world.gates.values()]
            lifts.extend(dock.frame() for dock in self.world.stations.values())
            lifts.extend(round(float(obj.value[0]), 5) for obj in self.world.obstacles.values())
            poses = []
            for r in self.robots:
                pose = r.pose.copy()
                pose[1] -= r.base
                poses.append(pose.round(5).tolist())
            self.frames.append([self.tick, lifts, *poses])

    def views(self):
        positions = [r.position.round(2).tolist() for r in self.robots]
        return {i: r.view(self.tick, positions[:i] + positions[i+1:])
                for i, r in enumerate(self.robots) if r.finish is None}

    def judge(self):
        near_line = False
        for r in self.robots:
            if r.finish is not None:
                continue
            if (abs(r.pose[1] - r.base) > WIDTH / 2 or r.pose[2] < (.44 if r.g1 else .14) or
                    r.walker.upright < .5 or r.pose[0] < -.8):
                self.emit("reset", lane=r.lane, stage=r.stage)
                r.reset(self.tick)
            elif r.obstacle.kind == "finish":
                near_line |= bool(r.pose[0] >= self.course.length - .08)
                if r.pose[0] >= self.course.length:
                    r.finish = self.tick
                    self.emit("finish", lane=r.lane)
            elif r.pose[0] >= r.obstacle.clear:
                if ((r.obstacle.kind in HANDS and self.world.stations[r.stage, r.lane].unlock is None)
                        or (r.obstacle.kind == "cargo" and self.world.obstacles[r.stage, r.lane].docked is None)):
                    self.emit("reset", lane=r.lane, stage=r.stage)
                    r.reset(self.tick)
                    continue
                self.emit("clear", lane=r.lane, stage=r.stage)
                if r.obstacle.kind in HANDS:
                    r.reach = Reach()
                r.stage += 1
                r.locked = None
        # The 25 Hz picture cannot resolve a one-step finish. Keep the signed
        # torso offsets in millimetres at the actual physics rate near the line.
        if self.record and near_line:
            self.line.append([self.tick, *[round(1000.*(float(r.pose[0])-self.course.length), 5)
                                          for r in self.robots]])

    def check_lead(self):
        if any(r.finish is not None for r in self.robots):
            return
        first = max(self.robots, key=lambda r: r.pose[0])
        if self.leader is None:
            if first.pose[0] > .3:
                self.leader = first.lane
        elif first.pose[0] > self.robots[self.leader].pose[0] + .09:
            self.emit("pass", lane=first.lane, previous=self.leader)
            self.leader = first.lane

    @property
    def done(self):
        return self.tick >= LIMIT or all(r.finish is not None for r in self.robots)

    def advance(self, views, votes):
        """Apply all votes to the frozen state, then run to the next decision point."""
        if self.done or set(views) != set(votes):
            raise ValueError("Expected one decision per active lane")
        for i, obs in views.items():
            self.decisions.append(self.robots[i].accept(self.tick, obs, votes[i], self.emit))
        end = min(self.tick + ROUND, LIMIT)
        while self.tick < end and not self.done:
            for r in self.robots:
                r.control(self.tick)
            for _ in range(self.substeps):
                self.tick += self.world.dt
                self.world.step(self.tick, self.robots, self.emit)
                self.judge()
                if self.done:
                    break
            for r in self.robots:
                r.finish_control()
                if r.finish is None:
                    r.sensors.update(r.position, r.velocity[:2])
            self.check_lead()
            if self.tick % (HZ // 25) == 0 or self.done:
                self.snapshot()
        for i in views:
            self.robots[i].close_row()
        if self.done:
            for r in self.robots:
                if r.finish is None:
                    self.emit("dnf", lane=r.lane)

    def result(self):
        results = []
        for r in self.robots:
            rank = None if r.finish is None else 1 + sum(
                rival.finish is not None and rival.finish < r.finish for rival in self.robots)
            results.append(dict(lane=r.lane, tick=r.finish, rank=rank, resets=r.restarts,
                                x=round(float(r.pose[0]), 4)))
        return results

    def header(self):
        # One kinematic tree is shared by all lanes and both visual detail levels.
        m = self.world.m
        root = self.world.bodies[0]
        rig = []
        for bid in range(root+1, m.nbody):
            if m.body_rootid[bid] != root:
                break
            joint = m.body_jntadr[bid]
            rig.append([int(m.body_parentid[bid]-root), m.body_pos[bid].tolist(),
                        m.body_quat[bid].tolist(), m.jnt_axis[joint].tolist(),
                        int(m.jnt_qposadr[joint])])
        return dict(format="easyembodied.race.v1", hz=HZ, limit=LIMIT, round_ticks=ROUND,
                    seed=self.seed, course=self.course.public(), names=self.names, rig=rig,
                    phases=self.world.phases, engine=f"MuJoCo {mj.__version__}", robot=self.world.robot, step_ms=self.world.dt)

    def packet(self):
        return dict(**self.header(), frames=self.frames, events=self.events, line=self.line,
                    decisions=self.decisions, results=self.result(), tick=self.tick)

    def run(self, field, progress=None):
        while not self.done:
            views = self.views()
            self.advance(views, field.choose(views))
            if progress:
                progress(self)
        return self.packet()
