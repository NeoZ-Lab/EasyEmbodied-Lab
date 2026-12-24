"""Read-only Panda prefix, on-demand State-JEPA and two physical continuations."""
from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass, replace
from math import dist
from time import perf_counter_ns

from ..config import require
from ..intervention.study import label, utility
from ..panda import ACTIONS, Cup, Sample
from ..records import digest

WINDOW = 19
HORIZON = 3
CONTEXT = 3
CAPACITY = WINDOW + HORIZON + CONTEXT - 1


@dataclass(frozen=True)
class Reading:
    """Observation after tick t and the command delivered during (t-1, t]."""
    tick: int
    x: tuple
    u: tuple
    phase: str

    def public(self):
        x = self.x
        return Sample(self.tick, x[:3], x[3], x[4:6], x[10:13] if x[13] else None, int(x[13]), self.u)


def residuals(tape):
    """Recompute arrived forecasts only. The target frame cannot enter its own predictor."""
    import numpy as np
    from playground.predict import limits, model

    require(len(tape) == CAPACITY and all(s.tick == tape[0].tick + i for i, s in enumerate(tape)),
            "Incomplete causal history")
    m = model("home")
    require(m.meta["horizon"] == HORIZON, "Wrong State-JEPA prediction horizon")
    calibrated = limits()["home"]
    encoded = []
    targets = []
    for step in tape:
        x = m.norm(np.asarray(step.x, dtype=np.float32), "x")
        encoded.append(m.net("online", x))
        targets.append(x)
    rows = []
    for end in range(CAPACITY - WINDOW, CAPACITY):
        origin = end - HORIZON
        cmd = tape[origin + 1]
        u = m.norm(np.asarray(cmd.u, dtype=np.float32), "u")
        pred = m.forecast(encoded[origin - CONTEXT + 1:origin + 1], u)
        err = float(np.sqrt(np.mean((pred - m.net("target", targets[end])) ** 2)))
        step = tape[end]
        threshold = float(calibrated.get(step.phase, {}).get("threshold", m.meta["threshold"]))
        rows.append(dict(origin=tape[origin].tick, command=cmd.tick, tick=step.tick,
                         error=err, threshold=threshold, ratio=err / threshold))
    return rows


@dataclass(frozen=True)
class Cue:
    observed: Cup
    tape: tuple[Reading, ...]

    def query(self):
        start = perf_counter_ns()
        rows = residuals(self.tape)
        peak = max(r["ratio"] for r in rows)
        # The original clipped prompt is deliberately absent from this new experiment.
        return replace(self.observed, ratio=peak), rows, (perf_counter_ns() - start) / 1e6


def _cue(w, tape):
    frames = tuple(tape)
    history = tuple(r.public() for r in frames[-WINDOW:])
    require(len(history) == WINDOW and history[-1].tick == w.frame, "Unaligned decision")
    a, b = history[0].cup_surface_m, history[-1].cup_surface_m
    delta = 1000 * dist(a[:2], b[:2]) if a and b else None
    views = w.first_view, w.optic
    require(w.est is not None and all(v and v["kind"] == "cup" for v in views), "Missing cup scan")
    obs = Cup("panda", history, tuple(1000 * float(v) for v in w.est), w.frame - w.estimate_tick,
              tuple(w.frame - v["capture_tick"] for v in views), tuple(v["rgb"] for v in views),
              views[-1]["size"], delta, None, None)
    return Cue(obs, frames)


def _pose(w):
    return dict(f=w.frame, pose=w.poses(), tip=w.robot.tip.tolist(), gap=float(w.robot.width),
                cup=w.d.body("cup").xpos.tolist(), door=float(w.q("door")), checks=w.fine_checks)


def _capture(w, draw):
    if w.terminal:
        return dict(realigns=w.rescans, violations=w.violations, checks=w.fine_checks,
                    pose=_pose(w) if draw else None)
    return _pose(w) if draw else None


def fork(seed, force, commit, *, draw=False, early=None, lead_ticks=12, pace=None):
    """After panda_lab.experiment.configure(), offer only a Cue to each decision function."""
    from panda_lab import experiment
    from panda_lab.explore import tray_world, validate
    from playground import features, plans, predict
    from playground.observed import ObservedPanda
    from playground.practice import question
    from playground.timeline import Snapshot

    validate(seed, [force])
    require(type(lead_ticks) is int and 1 <= lead_ticks <= 18, "Invalid advisor lead time")
    plan = plans.frozen("home")
    require(plan["id"] == "protect_progress" and plan["source"] == "flash", "Missing recorded plan")
    world = tray_world(force, base=ObservedPanda)
    w = world(scene="home", seed=seed, mode=plan["mode"], challenge="shift" if force else "normal")
    initial = experiment.fingerprint(Snapshot(w))
    w.use_prediction, w.answers = False, []
    history = deque(maxlen=CAPACITY)
    frames = [_pose(w)] if draw else []
    fired = False
    while not (q := question(w)):
        require(not w.terminal and w.frame < 120, "No decision opportunity")
        w.advance()
        history.append(Reading(w.frame, tuple(features.observation(w).tolist()),
                               tuple(features.command(w).tolist()), predict.bucket(w)))
        if draw:
            frames.append(_pose(w))
        if fired and pace:
            pace(w.frame)
        if early and w.current == "grasp" and w.phase_age == 21 - lead_ticks and not fired:
            early(_cue(w, history))
            fired = True
    require(q["id"] == "cup" and q["frame"] == 72 and tuple(q["choices"]) == ACTIONS
            and (not early or fired) and w.monitor is None, "Unexpected cup control boundary")
    cue = _cue(w, history)
    # No outcome, force, seed, saved prediction or simulator handle reaches the selector.
    decisions = commit(cue)
    require(decisions and all(d["action"] in ACTIONS for d in decisions.values()), "Invalid command")
    snap = Snapshot(w)
    start = experiment.fingerprint(snap)
    paths = {}
    for action in ACTIONS:
        path = experiment.branch(snap, action, capture=lambda loop: _capture(loop, draw))
        poses = path.pop("frames")
        summary = poses.pop()
        require(path["start"] == start and path["end"] - w.frame == len(poses), "Diverged fork")
        if draw:
            path["frames"] = frames[:-1] + poses + [summary["pose"]]
        del summary["pose"]
        path.update(summary)
        path["utility"] = utility(path, action)
        paths[action] = path
    obs = asdict(cue.observed)
    row = dict(id=f"pulse-{seed}-{force}", family=initial, reset_seed=seed, force_n=force,
               tick=w.frame, start=start, observation=obs, observation_sha256=digest(obs),
               tape_sha256=digest([asdict(r) for r in cue.tape]), decisions=decisions,
               outcomes=paths, label=label(paths))
    if draw:
        row["info"] = w.details()
    return row
