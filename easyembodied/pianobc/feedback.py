"""One DAgger round on the original training families only. No teacher acts in the plant."""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict

import numpy as np

from .. import data, piano
from ..config import require, resolve
from ..records import digest, local_sources
from .collection import SEEDS, scores
from .evaluate import observation
from .policy import Policy
from .prepare import arrays, checksum, read, write

SLOTS = (1, 2, 4, 5, 6, 7, 9, 10, 11, 12, 13, 14)


class Supervisor:
    """Use only observed key movement and score time to reproduce timed recovery."""

    def __init__(self):
        self.release = 0
        self.pending = False
        self.active = [False] * 5

    def choose(self, obs):
        from playground.instrument import ACTIVE
        self.active = [x > .018 if a else x >= ACTIVE
                       for x, a in zip(obs.angle_rad, self.active, strict=True)]
        j, age = obs.current, obs.phase
        if j is None:
            return (0,) * 5
        if age == 0:
            self.pending, self.release = True, 1
        elif self.pending:
            if self.active[j]:
                self.pending, self.release = False, max(obs.step - 2, age + 2)
            elif age > 2:
                self.pending, self.release = False, 0
            else:
                self.release = age + 1
        return tuple(int(k == j and age < self.release) for k in range(5))


def check_supervisor(train):
    x, y, ends = train
    for a, b in zip(ends[:-1], ends[1:], strict=True):
        teacher = Supervisor()
        labels = [teacher.choose(observation(x[i], data.FIRST_ONSET - 1 + i - a)) for i in range(a, b)]
        require(np.array_equal(np.asarray(labels), y[a:b]), "Expert mismatch on training demonstrations")
    return len(y)


def _rollout(job):
    path, family, melody, step, delay, slot = job
    student, supervisor = Policy(path), Supervisor()
    cfg = resolve(data.recipe(melody))
    world = piano._world(cfg, "custom", step, "clean")
    world.faults = {slot: delay}
    examples = []

    def callback(obs):
        guess = student.choose(obs)
        target = supervisor.choose(obs)
        if obs.tick >= data.FIRST_ONSET - 1:
            examples.append((data.state(asdict(obs)), target, guess))
        return guess

    result, trace = piano._perform(world, callback)
    x, y, attempted = [np.asarray(v, dtype=np.float32) for v in zip(*examples, strict=True)]
    applied = np.asarray([r["applied"] for r in trace[data.FIRST_ONSET - 1:-1]], dtype=np.float32)
    stats = dict(family=family, step=step, delay=delay, slot=slot, frames=len(x),
                 changed=int((y != attempted).any(axis=1).sum()), outcome=result)
    return stats, (x, y, attempted, applied)


def relabel(source, base, out, workers):
    require(workers > 0, "Invalid workers")
    originals = read(base / "models.json")
    require(read(base / "settings.json")["input_hash"] == checksum(source / "prepared.json")
            and checksum(base / "settings.json") == originals["settings"], "Wrong training collection")
    out.mkdir(parents=True, exist_ok=False)
    checked = check_supervisor(arrays(source, "train"))
    print("Matched expert training labels", checked, flush=True)
    panel = [(family, melody, step, delay, SLOTS[i % len(SLOTS)])
             for i, (family, melody) in enumerate(sorted(scores()["train"].items()))
             for step in data.STEPS for delay in (2, 6)]
    spec = dict(source=checksum(source / "prepared.json"), base=checksum(base / "models.json"),
                checked=checked, panel=panel, seeds=SEEDS, split="train", rounds=1,
                epochs=12, learning_rate=.001, actor="mlp", supervisor="key motion with bounded retry",
                scripts=local_sources("easyembodied/pianobc/feedback.py", "easyembodied/pianobc/policy.py",
                                      "easyembodied/piano.py", "playground/instrument.py", "playground/piano.py"))
    write(out / "protocol.json", spec)
    report = {}
    with ProcessPoolExecutor(workers) as pool:
        for seed in SEEDS:
            path = base / f"mlp-{seed}" / "selected"
            require(checksum(path / "policy.json") == originals["models"][f"mlp-{seed}"]["selected"],
                    "Actor changed after BC")
            records, arrays_ = zip(*pool.map(_rollout, ((path, *p) for p in panel)), strict=True)
            ends = np.cumsum([0] + [r["frames"] for r in records])
            x, y, actions, applied = (np.concatenate(v) for v in zip(*arrays_, strict=True))
            archive = out / f"feedback-{seed}.npz"
            np.savez_compressed(archive, x=x, y=y, attempted=actions, applied=applied, ends=ends)
            changed = sum(row["changed"] for row in records)
            report[str(seed)] = dict(records=records, changed=changed, rows=len(y), sha256=checksum(archive))
            print(seed, "episodes", len(records), "rows", len(y), "relabelled", changed, flush=True)
    write(out / "manifest.json", dict(protocol=digest(spec), data=report))
