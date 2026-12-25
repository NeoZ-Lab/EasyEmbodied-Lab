"""Translated copies of one Go2 rig, one clock and physical shared shutters."""
from __future__ import annotations

from copy import deepcopy
from functools import lru_cache
from xml.etree.ElementTree import Element

import mujoco as mj
import numpy as np

from easyembodied.games.courses import HANDS, HZ, PITCH, WIDTH
from ..common import body, box, s, xml_model
from ..locomotion import locomotion_xml
from ..quadruped import go2_xml
from ..relay_rig import HEIGHT, fixture
from .hands import Station, station
from .obstacles import RIGS, Obstacle, floor, rig


def centre(lane, count):
    return (lane - (count - 1) / 2) * PITCH


def rename(node, prefix):
    for part in node.iter():
        if name := part.get("name"):
            part.set("name", prefix + name)
        for attr in ("joint", "site", "body"):
            if ref := part.get(attr):
                part.set(attr, prefix + ref)
    return node


@lru_cache(maxsize=4)
def build(course, count, robot):
    root = go2_xml() if robot == "go2" else locomotion_xml("g1")
    # The upstream G1 scene also appends a second worldbody containing a floor.
    for extra in root.findall("worldbody")[1:]:
        root.remove(extra)
    root.find("option").set("integrator", "implicitfast")
    world, motors = root.find("worldbody"), root.find("actuator")
    model = world.find("body")
    servos = list(motors)
    sensors = root.find("sensor")
    instruments = list(sensors)
    sensors.clear()
    world.remove(model)
    world.remove(world.find("geom[@name='ground']"))
    for motor in servos:
        motors.remove(motor)
    for i in range(count):
        y = centre(i, count)
        dog = rename(deepcopy(model), f"r{i}_")
        dog.set("pos", s([0., y, .33 if robot == "go2" else .793]))
        world.append(dog)
        for motor in servos:
            motors.append(rename(deepcopy(motor), f"r{i}_"))
        for instrument in instruments:
            sensors.append(rename(deepcopy(instrument), f"r{i}_"))
        floor(world, course, y)
    # Keep Studio's spring, servo and contact masks. Each gate is one body spanning all lanes.
    node, actuators = Element("worldbody"), Element("actuator")
    fixture(node, actuators)
    for j, stage in enumerate(course.stages):
        if stage.kind == "gate":
            prefix = f"g{j}_"
            door = rename(deepcopy(node.find("body[@name='roller']")), prefix)
            door.set("pos", s([stage.x, 0., 0.]))
            boundary = door.find(f"geom[@name='{prefix}boundary']")
            boundary.set("size", s([.031, count * PITCH / 2, .563]))
            for geom in door.findall("geom"):
                if geom != boundary:
                    door.remove(geom)
            world.append(door)
            motors.append(rename(deepcopy(actuators.find("position[@name='door_drive']")), prefix))
        for i in range(count):
            lane = centre(i, count)
            if stage.kind == "fork":
                box(world, [stage.x, lane + stage.side, .4], [.86, .58, .8],
                    "ff8947", solid=True, name=f"fork{j}_{i}")
            elif stage.kind == "wave":
                bar = body(world, f"bar{j}_{i}", [stage.x, lane, .4], mocap=True)
                box(bar, [0., 0., 0.], [.28, .86, .8], "ff724b", solid=True,
                    name=f"wave{j}_{i}", solref=[.035, 1.])
            elif stage.kind == "gate":
                plate = rename(deepcopy(node.find("body[@name='treadle']")), f"p{j}_{i}_")
                plate.set("pos", s([stage.pad, lane + stage.side, .016]))
                world.append(plate)
            elif stage.kind in HANDS:
                station(world, motors, stage, lane, f"h{j}_{i}_")
            elif stage.kind in RIGS:
                rig(world, motors, stage, lane, f"o{j}_{i}_", robot, rename)
    m = xml_model(root)
    robots = {m.body(f"r{i}_{'base_link' if robot == 'go2' else 'pelvis'}").id for i in range(count)}
    for geom, bid in enumerate(m.geom_bodyid):
        if m.body_rootid[bid] in robots and m.geom_conaffinity[geom]:
            m.geom_conaffinity[geom] |= 2
            m.body_conaffinity[bid] |= 2
    if m.opt.timestep * HZ != (5 if robot == "go2" else 2):
        raise RuntimeError("Unexpected physics timestep")
    return m


class Gate:
    def __init__(self, m, d, j, stage, count):
        self.d, self.j, self.stage = d, j, stage
        self.lift = d.joint(f"g{j}_raise_gate").qpos
        self.motor = m.actuator(f"g{j}_door_drive").id
        self.plates = [d.joint(f"p{j}_{i}_plate_travel").qpos for i in range(count)]
        self.until = 0
        self.rising = False
        self.open = False

    def control(self, t, robots):
        if self.open and t >= self.until:
            if any(abs(r.pose[0] - self.stage.x) < .7 for r in robots):
                self.until = t + HZ // 4
            else:
                self.open = False
        self.d.ctrl[self.motor] = HEIGHT if self.rising or self.open else 0.

    def measure(self, t, touched, emit):
        pressed = {i for i in touched if self.plates[i][0] > .0029}
        # Sample all lanes before changing the state, so simultaneous triggers share credit.
        if not (self.rising or self.open) and pressed:
            for i in sorted(pressed):
                emit("press", lane=i, stage=self.j, mm=round(float(self.plates[i][0] * 1000), 2))
            self.rising = True
        if self.rising and self.lift[0] > 1.61:
            self.open = True
            self.rising = False
            self.until = t + round(self.stage.hold * HZ)
            emit("open", stage=self.j)


class World:
    def __init__(self, course, count, seed, robot):
        self.robot = robot
        self.m = m = build(course, count, robot)
        self.d = d = mj.MjData(m)
        self.dt = int(m.opt.timestep * HZ)
        self.phases = course.phases(seed)
        self.gates, self.waves, self.plates, self.barriers = {}, {}, {}, {}
        self.bodies = [m.body(f"r{i}_{'base_link' if robot == 'go2' else 'pelvis'}").id for i in range(count)]
        self.stations, self.handles = {}, {}
        self.obstacles, self.bars = {}, {}
        self.fans = []
        for j, stage in enumerate(course.stages):
            if stage.kind in RIGS:
                for i in range(count):
                    obj = self.obstacles[j, i] = Obstacle(m, d, stage, j, i, self.phases[j], robot)
                    if obj.wind:
                        self.fans.append(obj)
                    if stage.kind == "cargo":
                        self.bars[obj.bar] = obj
                    for geom in obj.colliders:
                        self.barriers[geom] = (j, i)
            if stage.kind in HANDS:
                for i in range(count):
                    dock = self.stations[j, i] = Station(m, d, j, i, stage)
                    for side, face in enumerate(dock.faces):
                        self.handles[face] = (dock, side)
            if stage.kind == "gate":
                self.gates[j] = Gate(m, d, j, stage, count)
                for i in range(count):
                    self.plates[m.geom(f"p{j}_{i}_treadle_face").id] = (j, i)
            if stage.kind == "wave":
                ids = [int(m.body(f"bar{j}_{i}").mocapid[0]) for i in range(count)]
                self.waves[j] = (stage, ids, np.array([centre(i, count) for i in range(count)]))
            if stage.kind in ("wave", "fork"):
                for i in range(count):
                    self.barriers[m.geom(f"{stage.kind}{j}_{i}").id] = (j, i)
        self.bumps = set()
        self.last_bump = {}
        self.move_waves(0)

    def move_waves(self, tick):
        for j, (stage, ids, lanes) in self.waves.items():
            offset = stage.wave(self.phases[j], tick / HZ)[0]
            self.d.mocap_pos[ids, 1] = lanes + offset

    def step(self, tick, robots, emit):
        """One step for all racers. No policy/network calls can advance this clock."""
        m, d = self.m, self.d
        self.move_waves(tick)
        for gate in self.gates.values():
            gate.control(tick, robots)
        for dock in self.stations.values():
            dock.control(tick, emit)
        for obj in self.obstacles.values():
            obj.control(tick)
        if self.fans:
            for i in self.bodies:
                d.xfrc_applied[i, 1] = 0.
            for obj in self.fans:
                distance = abs(robots[obj.i].pose[0] - obj.stage.x)
                if distance < 1.28:
                    d.xfrc_applied[self.bodies[obj.i], 1] = obj.wind * (1.-(distance/1.28)**2)
        if self.robot == "g1":
            for r in robots:
                r.walker.torques()
        mj.mj_step(m, d)
        touched = {j: set() for j in self.gates}
        bumps = set()
        for a, b in d.contact.geom:
            for first, other in ((a, b), (b, a)):
                if first in self.plates:
                    j, i = self.plates[first]
                    if m.body_rootid[m.geom_bodyid[other]] == self.bodies[i]:
                        touched[j].add(i)
                elif first in self.barriers:
                    bumps.add(self.barriers[first])
                elif first in self.handles:
                    dock, side = self.handles[first]
                    dock.touch(tick, side, m.geom_bodyid[other], emit)
                elif first in self.bars:
                    self.bars[first].touch(m.geom_bodyid[other], emit)
        for cart in self.bars.values():
            cart.measure(tick, emit)
        for j, gate in self.gates.items():
            gate.measure(tick, touched[j], emit)
        for j, i in sorted(bumps - self.bumps):
            if (j, i) in self.obstacles and tick-self.last_bump.get((j,i),-HZ) < HZ//2:
                continue
            self.last_bump[j, i] = tick
            emit("contact", stage=j, lane=i)
        self.bumps = bumps
