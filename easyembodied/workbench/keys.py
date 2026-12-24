"""G1 press intentions and measured contacts using the same runner as the scored experiments."""
from __future__ import annotations

from time import perf_counter_ns
from types import SimpleNamespace

from ..config import require
from ..piano import Options, _perform, _world
from ..records import digest

RULES = ("auto", "direct", "retry", "score")
LEARNED = ("gru", "mlp", "score_gru", "chunk")


class Poses:
    """The existing read-only post-integration tap. The teacher never sees this recorder."""

    def __init__(self, world):
        require(world.monitor is None and not world.use_prediction, "Expected the unassisted controller")
        self.frames = []
        self.step(world)

    def step(self, world):
        self.frames.append(dict(f=world.frame, pose=world.poses(),
                                keys=[i for i, down in enumerate(world.active) if down]))


def _perform_one(cfg, method, step, block, slot, model, *, drop=None):
    if model:
        model.reset()
    expert = method in ("auto", "direct", "retry")
    w = _world(cfg, method if expert else "custom", step, "clean")
    if block:
        w.faults = {slot: block}
    if drop is not None:
        from ..pianobc.evaluate import _intercept
        _intercept(w, slot, drop)
    w.monitor = tap = Poses(w)
    decisions = []

    def choose(obs):
        start = perf_counter_ns()
        if method == "score":
            action = tuple(int(i == obs.current and obs.phase < obs.step - 2) for i in range(5))
        else:
            action = model.choose(obs)
        elapsed = (perf_counter_ns() - start) / 1e6
        scores = model.last_scores if model else None
        decisions.append(dict(source=model.last_source if model else "score",
                              scores=None if scores is None else [float(x) for x in scores],
                              proposal=getattr(model, 'proposal', None), ms=elapsed))
        if method in ("clock", "rule", "ppo"):
            decisions[-1]["gate"] = model.last_gate
        return action

    metrics, stream = _perform(w, None if expert else choose)
    require(len(tap.frames) == len(stream) == metrics["end"] + 1, "Pose alignment failed")
    require(expert or len(decisions) == metrics["end"], "Missing model output")
    for index, frame in enumerate(tap.frames[1:]):
        # Intent was computed from observation at t. The physical effects appear at t+1.
        row = stream[index]
        obs = row["observation"]
        require(frame["f"] == obs["tick"] + 1, "Control tick mismatch")
        frame.update(intent=row["intent"], applied=row["applied"], onsets=row["onsets"],
                     input=obs, source=method, ms=None, scores=None)
        if not expert:
            frame.update(decisions[index])
    return dict(method=method, model=model.sha256 if model else None, threshold=model.threshold if model else None,
                result=metrics, frames=tap.frames, origin=digest(stream[0]["observation"]),
                matched=list(map(bool, w.matches))), w.details()


def play(case, models):
    require(set(case) - {"drop"} == {"melody", "step", "block", "slot"}, "Expected a score, tempo and one delay")
    drop = case.get("drop")
    require(drop is None or type(drop) is int and drop in (0, 1, 2, 3) and case["block"] == 0,
            "Choose a block or one dropped command")
    melody, step, block, slot = (case[k] for k in ("melody", "step", "block", "slot"))
    require(type(slot) is int and 0 <= slot < 16 and type(block) is int and 0 <= block <= 10,
            "Choose a valid note and delay")
    options = Options(melody=melody, steps=[step])
    options.validate((), 0)
    cfg = SimpleNamespace(seed=0, parameters=options)
    sides = []
    for name, student, muted in models:
        require(type(muted) is bool and (not muted or (student and name not in ("score_gru", "ppo", "clock", "rule"))),
                "Only learned sensor policies support muted feedback")
        kind = {"dagger": "mlp", "guard": "gru", "ppo": "gru", "gru17": "gru", "clock": "gru", "rule": "gru"}.get(name, name)
        require((student is not None and kind in LEARNED and student.kind == kind)
                or (name in RULES and student is None), "Unknown piano policy")
        if student is not None:
            student.mute = muted
        result, info = _perform_one(cfg, name, step, block, slot, student, drop=drop)
        if name == "ppo":
            result.update(base_model=student.base_hash, actor_seed=student.actor.seed)
        result['muted'] = muted
        sides.append(result)
    require(len(sides) == 2 and sides[0]["result"]["start"] == sides[1]["result"]["start"]
            and sides[0]["origin"] == sides[1]["origin"], "Piano reset mismatch")
    return dict(info=info, sides=sides, focus=32 + step * slot + (drop or 0), hz=25, task="piano", case=case)
