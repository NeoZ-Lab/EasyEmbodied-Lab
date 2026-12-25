"""Public obstacle geometry. Distances are in metres relative to each lane."""
from dataclasses import asdict, dataclass
import math
import random

WIDTH = 2.92
PITCH = 3.24
RATE = 50
# Integer milliseconds permit both Go2 (5 ms) and G1 (2 ms) finish judging.
HZ = 1000
ROUND = 2 * HZ
BOOST = 4 * HZ
LIMIT = 60 * HZ
MAX_LANES = 12
HANDS = ("button", "lever", "dual", "code")
HUMANOID = (*HANDS, "cargo")
DYNAMIC = ("wave", "rotor", "pendulum", "bridge")


@dataclass(frozen=True)
class Stage:
    kind: str
    x: float
    side: float = 0.0   # Fork island offset, or pressure plate offset
    period: float = 0.0
    hold: float = 0.0
    wind: float = 0.0   # Peak crosswind (newtons for Go2), visible at the bridge entrance

    @property
    def clear(self):
        return self.x + {"fork": 1.05, "bridge": 1.78, "rotor": 1.58,
                         "pendulum": .82, "cargo": 2.36}.get(self.kind, .65)

    @property
    def pad(self):
        return self.x - 1.85

    @property
    def routes(self):
        return {"wave": ("left", "right"), "fork": ("left", "right"),
                "button": ("push_left", "push_right"), "lever": ("tip_left", "tip_right"),
                "dual": ("both", "sequence"),
                "bridge": ("left", "right"),
                "rotor": ("left", "right", "rush_left", "rush_right"),
                "pendulum": ("left", "right", "rush_left", "rush_right"),
                "code": ("left_first", "right_first"),
                "cargo": ("haul_left", "haul_right"),
                "gate": ("press", "draft"), "finish": ("finish",)}[self.kind]

    @property
    def handles(self):
        y = .145 if self.kind in ("dual", "code") else .83
        return (y, -y)

    @property
    def bridge(self):
        # Centrelines and full widths. The short, inner plank rolls sideways.
        return tuple((.46*sgn, .64) if self.side == sgn else (.91*sgn, .88)
                     for sgn in (1, -1))

    def targets(self):
        """Two coloured course beacons, ordered as in routes. +Y is left."""
        if self.kind == "gate":
            return ((self.pad, self.side), (self.x + 1., 0.))
        if self.kind in HANDS:
            y = 0. if self.kind in ("dual", "code") else .68
            return ((self.x - .435, y), (self.x - .435, -y))
        if self.kind == "fork":
            # Midpoints between the island and the edge of the usable deck.
            return tuple((self.clear + .3, (self.side + sign * (WIDTH / 2 + .29)) / 2)
                         for sign in (1, -1))
        if self.kind == "wave":
            return ((self.clear + .3, .96), (self.clear + .3, -.96))
        if self.kind == "bridge":
            return tuple((self.clear + .45, y) for y, _ in self.bridge)
        if self.kind in ("rotor", "pendulum", "cargo"):
            y = {"rotor": 1.025, "pendulum": .96, "cargo": .85}[self.kind]
            return ((self.clear + .4, y), (self.clear + .4, -y))
        return ((self.x + 1., 0.), (self.x + 1., 0.))

    def wave(self, phase, seconds):
        angular = math.tau / self.period
        angle = phase + angular * seconds
        return .84 * math.sin(angle), .84 * angular * math.cos(angle)

    def public(self):
        spec = dict(**asdict(self), clear=self.clear, targets=self.targets())
        if self.kind in HANDS:
            spec.update(handles=self.handles)
        if self.kind == "bridge":
            spec.update(planks=self.bridge, span=2.56)
        return spec


@dataclass(frozen=True)
class Course:
    key: str
    zh: str
    en: str
    stages: tuple[Stage, ...]

    @property
    def length(self):
        return self.stages[-1].x

    @property
    def robots(self):
        return ("g1",) if any(s.kind in HUMANOID for s in self.stages) else ("go2", "g1")

    def phases(self, seed):
        rng = random.Random(seed)
        return [rng.random() * math.tau if s.kind in DYNAMIC else 0. for s in self.stages]

    def public(self):
        return dict(key=self.key, zh=self.zh, en=self.en, length=self.length,
                    width=WIDTH, pitch=PITCH, robots=self.robots, stages=[s.public() for s in self.stages])


CLASSIC = {c.key: c for c in (
    Course("surf", "激浪摆阵", "Tidal Rush", (
        Stage("wave", 2.8, period=6.4), Stage("wave", 7.2, period=5.2),
        Stage("gate", 12.6, side=.94, hold=6.), Stage("finish", 15.))),
    Course("canyon", "峡谷岔路", "Split Canyon", (
        Stage("fork", 2.9, side=.26), Stage("fork", 7.4, side=-.26),
        Stage("fork", 11.9, side=.22), Stage("finish", 15.))),
    Course("signal", "触灯疾走", "Signal Sprint", (
        Stage("button", 3.3), Stage("wave", 7.6, period=5.6),
        Stage("button", 11.7), Stage("finish", 14.))),
    Course("locks", "拨杆开闸", "Floodgates", (
        Stage("fork", 2.9, side=-.26), Stage("lever", 7.2),
        Stage("gate", 12.6, side=-.94, hold=6.), Stage("finish", 15.))),
    Course("final", "水上总决赛", "Grand Finale", (
        Stage("wave", 2.8, period=5.6), Stage("fork", 7., side=.23),
        Stage("dual", 11.), Stage("gate", 15.9, side=.95, hold=6.),
        Stage("finish", 18.))),
)}

HARD = {c.key: c for c in (
    Course("skyway", "云桥险渡", "Sky Crossing", (
        Stage("bridge", 3.7, side=1, period=4.7, wind=-7.),
        Stage("bridge", 9.3, side=-1, period=4.1, wind=-6.),
        Stage("bridge", 14.9, side=1, period=3.7, wind=7.5), Stage("finish", 18.))),
    Course("vortex", "逆旋风车", "Counterspin", (
        Stage("rotor", 3.6, side=1, period=6.4), Stage("pendulum", 8., period=5.8),
        Stage("rotor", 12.35, side=-1, period=5.6),
        Stage("gate", 17.45, side=-.95, hold=3.4), Stage("finish", 19.5))),
    Course("cipher", "钟摆密令", "Pendulum Code", (
        Stage("code", 3.3, side=-1), Stage("pendulum", 7.3, period=5.4),
        Stage("fork", 11.1, side=.31), Stage("code", 15.4, side=1),
        Stage("finish", 18.))),
    Course("freight", "重载码头", "Freight Dock", (
        Stage("cargo", 3.1), Stage("rotor", 9.1, side=-1, period=6.8),
        Stage("lever", 13.3), Stage("gate", 17.6, side=.95, hold=3.8),
        Stage("finish", 19.8))),
    Course("summit", "深水总决战", "Deepwater Final", (
        Stage("pendulum", 2.8, period=5.9), Stage("bridge", 7.2, side=-1, period=4.4),
        Stage("code", 11.3, side=-1), Stage("cargo", 14.55),
        Stage("gate", 20., side=-.95, hold=3.8), Stage("finish", 22.))),
)}
COURSES = {**CLASSIC, **HARD}
SERIES = {"classic": CLASSIC, "hard": HARD, "all": COURSES}
