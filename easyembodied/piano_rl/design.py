"""Fixed decision schedule and grouped perturbations. Author ZZH."""
from __future__ import annotations

from random import Random

from .. import data, piano
from ..config import require, resolve
from ..pianobc.prepare import checksum, read, write
from ..records import digest, local_sources
from .policy import ACTIONS, FEATURES

SEEDS = (17, 41, 83)
TRAIN_PATTERN = [0]*4 + [1, 2, 4]*2 + [-1, -2]*3
# Positive d blocks the first d requests. Negative d drops the command at offset -d.
PANELS = dict(clean=[0]*4, jam=[1, 2, 3, 5], drop=[-1, -2, -1, -2], mixed=[1, 5, -1, -3])
TEST_STEPS = (6, 8, 10, 12)
PAIRED = ("expert", "gru", "clock", "rule", "ppo-17", "ppo-41", "ppo-83")
SOURCE = ("easyembodied/piano.py", "easyembodied/data.py", "easyembodied/pianobc/policy.py",
          "playground/piano.py", "playground/instrument.py", "playground/common.py",
          "easyembodied/piano_rl/design.py", "easyembodied/piano_rl/policy.py",
          "easyembodied/piano_rl/train.py", "easyembodied/piano_rl/environment.py")


def parent(base):
    return base / "compact/gru-17/selected"


def inputs(base):
    plan = read(base / "runs/plan.json")
    data.planned(plan)
    meta = read(base / "runs/manifest.json")
    cfg = read(base / "compact/settings.json")
    saved = read(base / "compact/models.json")
    require([len(plan[s]) for s in ("train", "validation", "test")] == [72, 24, 24]
            and digest(plan) == meta["plan_sha256"] == cfg["protocol"]["plan_sha256"]
            and saved["settings"] == checksum(base / "compact/settings.json")
            and set(cfg["input_splits"]) == {"train", "validation"}
            and saved["models"]["gru-17"]["selected"] == checksum(parent(base) / "policy.json"),
            "Wrong BC data split or GRU checkpoint")
    return plan


def protocol(base, workers, updates, smoke):
    require(workers in (1, 2, 4, 8) and 1 <= updates <= 128, "Invalid rollout budget")
    groups = inputs(base)
    return dict(author="ZZH", version=1, plan=digest(groups),
                parents={s: digest(rows) for s, rows in groups.items()},
                base=checksum(parent(base) / "policy.json"), sources=local_sources(*SOURCE),
                seeds=[17] if smoke else list(SEEDS), smoke=smoke, hz=25, workers=workers,
                features=FEATURES, actions=ACTIONS, opportunities="once per slot on a released requested key",
                train_pattern=TRAIN_PATTERN, train_steps=[6, 10], updates=updates, rollout=512,
                ppo=dict(batch_size=128, n_epochs=6, learning_rate=.003, gamma=.95,
                         gae_lambda=.85, clip_range=.2, ent_coef=.01, vf_coef=.5, max_grad_norm=.5),
                reward=dict(hit=1., extra=-1., timing_s=-.25, edits=-.001, fall=-2.),
                validation=dict(steps=[8], panels=["mixed"], purpose="frozen actor check only"),
                test=dict(steps=list(TEST_STEPS), panels=PANELS, slots=[2, 5, 9, 13],
                          methods=list(PAIRED), seeds="aggregate within family",
                          controls=dict(gru="always keep", clock="release at age 2 or later",
                                        rule="release after sensed edge or age > 2"),
                          primary="mean physical F1 of PPO minus GRU, equal weight for every condition",
                          uncertainty="5000 paired family bootstrap draws, seed 9024",
                          scope="new perturbations on previously studied holdout families"),
                selection="last update only, no validation or test selection")


def register(base, out, workers, updates, smoke=False):
    spec = protocol(base, workers, updates, smoke)
    out.mkdir(parents=True, exist_ok=False)
    write(out / "plan.json", spec)
    print("Registered", digest(spec), flush=True)


def verify(base, out):
    spec = read(out / "plan.json")
    require(spec == protocol(base, spec["workers"], spec["updates"], spec["smoke"]),
            "Changed training settings, source, split or parent")
    return spec


def training_case(train, index):
    """Cycle through all 72 training parents before repeating, with new fault positions."""
    parents = sorted(train)
    cycle, offset = divmod(index, len(parents))
    Random(7613 + cycle).shuffle(parents)
    key = parents[offset]
    rng = Random(81234 + index)
    faults = TRAIN_PATTERN.copy()
    rng.shuffle(faults)
    return key, train[key], rng.choice((6, 10)), faults


def panel_case(family, panel):
    faults = [0]*16
    row = PANELS[panel].copy()
    Random(2378 + int(family.rsplit("-", 1)[1])).shuffle(row)
    for slot, case in zip((2, 5, 9, 13), row):
        faults[slot] = case
    return faults


def world(sequence, step, faults, *, expert=False):
    """Apply perturbations only at the existing actuator boundary, after press intent."""
    cfg = resolve(data.recipe(sequence))
    w = piano._world(cfg, "auto" if expert else "custom", step, "clean")
    w.faults = {i: code for i, code in enumerate(faults) if code > 0}
    drops = {w.notes[i][0] - code: w.notes[i][1] for i, code in enumerate(faults) if code < 0}
    advance = w.player.advance

    def deliver(command):
        key = drops.get(w.frame + 1)
        if key is not None:
            command[key] = 0.
        advance(command)

    w.player.advance = deliver
    return w
