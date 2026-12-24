"""Fixed right hand, five binary presses. Leave PD, contacts and matching in Studio."""
from dataclasses import asdict, dataclass, field
from hashlib import sha256

from .config import Task, require
from .records import digest, local_sources


@dataclass(frozen=True)
class Keys:
    tick: int                    # after this many completed 40 ms controls
    step: int                    # scheduled interval between onsets
    phase: int                   # age of the scheduled note at the upcoming actuation
    current: int | None          # finger 0..4, None before and after the music
    next_key: int | None
    angle_rad: tuple
    speed_rad_s: tuple
    finger_rad: tuple
    previous: tuple              # requested press, never the private actuator override


@dataclass(frozen=True)
class Options:
    melody: str = "0123432102431210"
    steps: list = field(default_factory=lambda: [8])
    conditions: list = field(default_factory=lambda: ["clean", "delay2", "delay6"])

    def validate(self, methods, seed):
        require(seed <= 9999, "Use a Studio seed in 0..9999")
        require(isinstance(self.melody, str) and len(self.melody) == 16 and
                set(self.melody) <= set("01234"), "Enter 16 right-hand notes using 0..4")
        require(isinstance(self.steps, list) and self.steps
                and all(type(k) is int and k in (6, 8, 10, 12) for k in self.steps)
                and len(set(self.steps)) == len(self.steps), "Choose unique steps from 6, 8, 10, 12")
        require(isinstance(self.conditions, list) and self.conditions
                and all(k in ("clean", "delay2", "delay6") for k in self.conditions)
                and len(set(self.conditions)) == len(self.conditions), "Unknown or repeated delay")
        return set(Keys.__annotations__)


def _sample(w):
    # The next note is public score information. Faults, hit flags and the lock are private.
    i, phase = divmod(w.frame + 1 - w.start, w.step)
    def note(index):
        return w.notes[index][1] - 5 if 0 <= index < w.count else None

    return Keys(w.frame, w.step, phase, note(i), note(i + 1),
                tuple(w.player.values[w.finger_ids[5:]].tolist()),
                tuple(w.d.qvel[w.key_dof[5:]].tolist()),
                tuple(w.d.qpos[w.player.drive_q[33::2]].tolist()),
                tuple(int(x) for x in w.intended[5:]))


def presses(action):
    require(isinstance(action, (tuple, list)) and len(action) == 5
            and all(type(k) in (bool, int) and k in (0, 1) for k in action),
            "Expected five binary presses [C5, D5, E5, F5, G5]")
    return tuple(int(k) for k in action)


def _world(cfg, method, step, condition):
    from playground.catalog import create
    from playground.piano import Piano

    phrase = dict(step=step, columns=[1 << (int(j) + 5) for j in cfg.parameters.melody])
    if method == "custom":
        class External(Piano):
            def play(self, f):
                # Bypass the entire expert chooser. Studio still applies actuator failures,
                # simulates key contacts, counts misses and scores physical note edges.
                # A new missed deadline starts the next measured re-entry gap.
                overdue = f - self.window - 1
                if any(not self.matches[i] for i in self.lookup.get(overdue, ())):
                    self.first_miss, self.first_reentry = overdue, None
                self.releases[:] = 0
                for j, pressed in enumerate(self.requested):
                    self.releases[5 + j] = f + pressed

        w = External(seed=cfg.seed, mode="auto", challenge="custom", phrase=phrase)
    else:
        w = create("piano", cfg.seed, method, "custom", phrase=phrase)
    if condition != "clean":
        w.faults = {3 + cfg.seed % 10: {"delay2": 2, "delay6": 6}[condition]}
    return w


def fingerprint(w):
    import mujoco as mj
    import numpy as np
    spec = mj.mjtState.mjSTATE_INTEGRATION
    state = np.empty(mj.mj_stateSize(w.m, spec))
    mj.mj_getState(w.m, w.d, state, spec)
    return sha256(state.tobytes() + w.player.feed.tobytes()).hexdigest()


def _perform(w, choose=None):
    initial = fingerprint(w)
    obs = _sample(w)
    trace = [dict(observation=asdict(obs))]
    while not w.terminal:
        require(w.frame < w.duration, "Piano episode did not terminate")
        if choose is not None:
            w.requested = presses(choose(obs))
        begin = len(w.onsets)
        w.advance()
        want = [int(k) for k in w.intended[5:]]
        given = [int(k) for k in w.last_order[5:]]
        require(not any(w.intended[:5]) and not any(w.last_order[:5]), "Left-hand action")
        if choose is not None:
            require(tuple(want) == w.requested, "The submitted press was replaced")
        trace[-1].update(intent=want, applied=given, onsets=[n for _, n in w.onsets[begin:]])
        obs = _sample(w)
        trace.append(dict(observation=asdict(obs)))
    stats = w.stats()
    # Partial episodes count all remaining scheduled notes as misses.
    stats.update(fn=w.count - w.hit, f1=round(2 * w.hit / max(1, w.actual + w.count), 4))
    result = dict(ok=w.terminal == "success", end=w.frame, seconds=w.frame / 25,
                  start=initial, final=fingerprint(w), failure="fall" if w.fall else
                  ("misses" if w.terminal != "success" else None),
                  onsets=w.onsets, injected=w.injected, recovered=len(w.recover),
                  intended_sha256=digest([s["intent"] for s in trace[:-1]]),
                  action_sha256=digest([s["applied"] for s in trace[:-1]]), **stats)
    return result, trace


def run(cfg):
    trials = []
    for step in cfg.parameters.steps:
        for condition in cfg.parameters.conditions:
            decisions, paths, streams = {}, {}, {}
            for method in cfg.methods:
                w = _world(cfg, method, step, condition)
                paths[method], streams[method] = _perform(w, cfg.begin_episode() if method == "custom" else None)
                decisions[method] = dict(action=method, reason=method,
                                         source="local" if method == "custom" else "rule")
            require(len({p["start"] for p in paths.values()}) == 1 and
                    len({digest(s[0]["observation"]) for s in streams.values()}) == 1,
                    "Mismatched first observation or physical reset")
            ref = cfg.methods[0]
            trials.append(dict(id=f"{condition}-{step}-{cfg.seed}", group=condition, tick=0,
                               start=paths[ref]["start"], observation=streams[ref][0]["observation"],
                               decisions=decisions, outcomes=paths, streams=streams,
                               score=[[t, key-5] for t, key, _ in w.notes],
                               disturbance=[[w.notes[i][0], delay] for i, delay in w.faults.items()]))
    return dict(trials=trials, evidence=dict(origin="mujoco", hz=25, models={},
                controllers=local_sources("playground/piano.py", "playground/instrument.py",
                                          "playground/common.py"),
                control="G1 PD", midi=[72, 74, 76, 77, 79], window=2, success_f1=0.9))


TASK = Task("piano", "g1", "playground.piano", "key.intent5", 25,
            ("auto", "direct", "retry"), Options, run)
