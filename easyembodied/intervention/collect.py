"""Instrument the shared cup fork without touching its controller or its branch labels."""
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from multiprocessing import get_context
from pathlib import Path
from time import perf_counter_ns

from ..config import Run, require
from ..panda import Options, TASK, _trial
from ..records import digest, encode, local_sources
from .study import SPLITS, cases, file_hash, label, manifest, read, utility, write


class _TimedWatch:
    """Wall time of one standard monitor update including its own depth read."""

    def __init__(self, inner):
        self.inner = inner
        self.times = []

    def __getattr__(self, key):
        return getattr(object.__getattribute__(self, "inner"), key)

    def step(self, world):
        begin = perf_counter_ns()
        self.inner.step(world)
        self.times.append((perf_counter_ns() - begin) / 1e6)


def _profiled():
    from playground.observed import ObservedPanda

    class Profiled(ObservedPanda):
        first_check_ms = None

        def advance(self):
            if self.frame == 0:
                self.monitor = _TimedWatch(self.monitor)
            if self.frame == 72:
                # Both fixed actions ignore predictions. No post-choice JEPA evaluation
                # is needed. A regression test compares exact final integration states.
                require(not self.use_prediction, "Unexpected predictor control")
                self.monitor = None
            return super().advance()

        def check_center(self):
            begin = perf_counter_ns()
            super().check_center()
            if self.first_check_ms is None:
                self.first_check_ms = (perf_counter_ns() - begin) / 1e6

    return Profiled


def _capture(world):
    if world.frame == 72:
        return list(world.monitor.times)
    if world.terminal:
        return dict(violations=world.violations, realigns=world.rescans,
                    fine_checks=world.fine_checks, check_ms=world.first_check_ms,
                    failure=None if world.terminal == "success" else world.headline)
    return None


def trial(seed, force, choose=None):
    """Run inside panda_lab.experiment.configure(). Choose sees only immutable observations."""
    sealed = {}

    def commit(obs):
        require(not sealed, "More than one decision")
        sealed["observation_sha256"] = digest(asdict(obs))
        if choose:
            sealed["frozen"] = choose(obs)
        return "reuse"  # The fixed reference, before either continuation exists.

    cfg = Run(TASK, Options(), ("custom",), seed, "cpu", choose=commit)
    row = _trial(cfg, "shift" if force else "normal", seed, force, world_cls=_profiled(), capture=_capture)
    require(row["tick"] == 72 and digest(row["observation"]) == sealed["observation_sha256"],
            "The committed observation changed")
    del row["decisions"]  # Discard the collection callback's reference, not a predictor.
    row.update(**sealed, force_n=force, reset_seed=seed)
    for action, path in row["outcomes"].items():
        trace = path.pop("frames")
        require(len(trace) == path["end"] - row["tick"] + 1
                and len(trace[0]) == row["tick"], "Missing ticks in instrumented fork")
        require(row.setdefault("monitor_ms", trace[0]) == trace[0], "Diverged history")
        path.update(trace[-1])
        path["utility"] = utility(path, action)
    row["label"] = label(row["outcomes"])
    return row


_frozen = None


def _init(fit):
    from panda_lab import experiment
    experiment.configure()
    if fit is not None:
        global _frozen
        from .model import frozen_policy
        _frozen = frozen_policy(fit)


def _job(args):
    seed, force = args
    return trial(seed, force, _frozen)


def collect(root, split, workers=1):
    """Always write a new split. Lock the model inventory before spending the test panel."""
    from importlib.metadata import version
    from panda_lab import assets

    require(split in SPLITS and workers > 0, "Invalid collection options")
    spec = manifest(root)
    fit = root / "fit" if split == "test" else None
    if fit:
        from .model import verify_fit
        verify_fit(root)
    assets.verify(assets.directory())
    plan = spec["plan"]
    todo = cases(plan, split)
    path = root / f"{split}.jsonl"
    ticket = dict(split=split, spec=digest(spec), cases=len(todo), frozen=file_hash(
        fit / "freeze.json") if fit else None, collect=local_sources("easyembodied/intervention/collect.py"),
        versions={name: version(name) for name in ("numpy", "mujoco")})
    write(root / f"{split}-start.json", ticket)
    with path.open("x", encoding="utf-8") as out, ProcessPoolExecutor(
            max_workers=workers, initializer=_init, initargs=(fit,), mp_context=get_context("spawn")) as pool:
        families = {}
        for i, row in enumerate(pool.map(_job, todo), 1):
            seed = row["reset_seed"]
            require(families.setdefault(seed, row["family"]) == row["family"], "Reset varied across forces")
            row.update(split=split, panel="novel" if row["force_n"] in plan["novel"] else "common")
            out.write(encode(row) + "\n")
            if i % 18 == 0 or i == len(todo):
                out.flush()
                print(f"{split} {i}/{len(todo)}", flush=True)
    require(len(set(families.values())) == len(families), "Physical family duplicated")
    record = dict(**ticket, sha256=file_hash(path), families=list(families.values()))
    write(root / f"{split}.json", record)
    return record
