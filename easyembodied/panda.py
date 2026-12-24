"""One causal decision in the existing Panda world. Both actions run from one snapshot."""
from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass
from hashlib import sha256
from math import dist, isfinite

from .config import Task, require
from .records import digest, local_sources

SEEDS = (*range(8), *range(440, 456))
ACTIONS = ("reuse", "inspect")


@dataclass(frozen=True)
class Sample:
    tick: int
    tip_m: tuple
    width_m: float
    fingers_m_s: tuple
    cup_surface_m: tuple | None
    pixels: int
    command: tuple


@dataclass(frozen=True)
class Cup:
    robot: str
    history: tuple[Sample, ...]
    estimated_mm: tuple
    estimate_age: int
    wrist_age: tuple
    wrist_rgb332: tuple
    size: int
    displacement_mm: float | None
    ratio: float | None
    prompt_peak: float | None


@dataclass(frozen=True)
class Options:
    scene: str = "both"
    panel: str | dict = "single"
    prediction: str = "control"
    threshold_mm: float = 8.0

    def validate(self, methods, seed):
        require(self.scene in ("normal", "shift", "both"), "Choose normal, shift or both")
        if isinstance(self.panel, dict):
            from panda_lab.explore import validate
            require(set(self.panel) == {"starts", "forces"} and self.scene == "both",
                    "A force panel requires starts, forces and scene=both")
            n, forces = self.panel["starts"], self.panel["forces"]
            require(type(n) is int and n > 0, "Choose a positive number of starts")
            require(isinstance(forces, list), "Expected a list of forces")
            validate(seed + n - 1, forces)
            require(len(set(forces)) == len(forces) and 0 in forces and len(forces) > 1,
                    "Compare distinct forces including the zero-force baseline")
        else:
            require(self.panel in ("single", "legacy"), "Choose single seed or legacy panel")
            require(self.panel == "single" or seed == 0, "The fixed panel requires seed=0")
        require(self.prediction in ("off", "monitor", "control"), "Unknown prediction mode")
        require(type(self.threshold_mm) in (int, float) and isfinite(self.threshold_mm)
                and self.threshold_mm > 0, "Expected a positive visual displacement threshold")
        fields = set(Cup.__annotations__)
        if self.prediction != "control":
            require(not {"jepa", "raw_peak", "mixed"}.intersection(methods),
                    "The selected methods require prediction=control")
            fields -= {"ratio", "prompt_peak"}
        return fields


def _read(w):
    from playground.features import command, observation

    # Exactly the same calibrated, simulated segmentation + depth stream as state-JEPA.
    # A centroid is an observation of a visible surface, not the cup's world pose.
    x = observation(w).tolist()
    return Sample(w.frame, tuple(x[:3]), x[3], tuple(x[4:6]),
                  tuple(x[10:13]) if x[13] else None, int(x[13]), tuple(command(w).tolist()))


def _decide(cfg, obs, stored):
    def gate(value):
        return ("inspect", "above") if value > 1 else ("reuse", "below")

    def visual():
        if obs.displacement_mm is None:
            return "inspect", "missing"
        return gate(obs.displacement_mm / cfg.parameters.threshold_mm)

    rules = {
        "reuse": ("rule", lambda: ("reuse", "base")),
        "inspect": ("rule", lambda: ("inspect", "always")),
        "visual": ("depth", visual),
        "jepa": ("state_jepa", lambda: gate(obs.prompt_peak)),
        "raw_peak": ("state_jepa", lambda: gate(obs.ratio)),
        "custom": ("local", lambda: (cfg.choose(obs), "custom")),
        "mixed": ("recorded_votes" if stored and stored["reason"] == "agreed" else "state_jepa",
                  lambda: (stored["mixed"], stored["reason"])),
    }
    decisions = {}
    for name in cfg.methods:
        source, choose = rules[name]
        action, reason = choose()
        require(type(action) is str and action in ACTIONS, f"{name} must choose {ACTIONS}")
        decisions[name] = dict(action=action, source=source, reason=reason)
    return decisions


def _trial(cfg, scene, seed, force=None, *, world_cls=None, capture=None):
    from panda_lab import experiment as old
    from playground import predict
    from playground.observed import ObservedPanda
    from playground.practice import question
    from playground.timeline import Snapshot

    opt = cfg.parameters
    world = world_cls or ObservedPanda
    if force is not None:
        from panda_lab.explore import tray_world
        world = tray_world(force, base=world)
    w = world(scene="home", seed=seed, mode="auto", challenge=scene)
    family = old.fingerprint(Snapshot(w))
    w.answers = []
    # This question only supplies physical actions. No live model or lookup can affect
    # the prefix or the shared continuation. Scores are dispatched at the boundary below.
    w.use_prediction = False
    if opt.prediction != "off":
        predict.attach(w)
        require(w.monitor is not None and "home" in predict.limits(), "Missing home predictor")
    history, residuals = deque(maxlen=19), deque(maxlen=19)
    while not (q := question(w)):
        require(not w.terminal and w.frame < 120, "Cup decision was never reached")
        w.advance()
        history.append(_read(w))
        m = w.monitor
        if m is not None and m.score is not None:
            residuals.append(dict(origin=m.last_start, tick=w.frame, error=m.score, threshold=m.limit,
                                  ratio=w.raw_recent[-1], legacy=m.recent[-1], clipped=w.raw_recent[-1] > 6))
    require(q["id"] == "cup" and tuple(q["choices"]) == ACTIONS and len(history) == 19,
            "Unexpected physical opportunity")
    snapshot = Snapshot(w)
    start = old.fingerprint(snapshot)
    a, b = history[0].cup_surface_m, history[-1].cup_surface_m
    displacement = 1000 * dist(a[:2], b[:2]) if a and b else None
    if opt.prediction != "off":
        require(len(residuals) == 19 and residuals[-1]["tick"] == w.frame, "Incomplete JEPA window")
    control = opt.prediction == "control"
    views = (w.first_view, w.optic)
    require(w.est is not None and all(v and v["kind"] == "cup" for v in views), "Missing wrist scan")
    obs = Cup("panda", tuple(history), tuple(1000 * float(x) for x in w.est),
              w.frame - w.estimate_tick, tuple(w.frame - v["capture_tick"] for v in views),
              tuple(v["rgb"] for v in views),
              views[-1]["size"], displacement,
              max(x["ratio"] for x in residuals) if control else None,
              max(x["legacy"] for x in residuals) if control else None)
    stored = old.select(w) if "mixed" in cfg.methods else None
    if stored:
        require(stored["prompt_peak"] == obs.prompt_peak, "Inconsistent prompt")
    cfg.begin_episode()
    choices = _decide(cfg, obs, stored)
    # Do not open reference.json or archived outcomes. Run both alternatives after commitment.
    paths = {name: old.branch(snapshot, name, capture=capture) for name in ACTIONS}
    require(all(p["start"] == start for p in paths.values()), "Start mismatch")
    group = scene if force is None else f"{force} N"
    key = f"{scene}-{seed}" if force is None else f"pulse-{seed}-{force}"
    return dict(id=key, group=group, tick=w.frame, family=family, start=start,
                observation=asdict(obs), decisions=choices, outcomes=paths,
                legacy_image_ages=q["age"], signals=list(residuals), advice=stored,
                wrist_sha256=digest(obs.wrist_rgb332))


def run(cfg):
    from panda_lab import assets, experiment as old

    assets.verify(assets.directory())
    opt = cfg.parameters
    previous = old.configure()
    try:
        if isinstance(opt.panel, dict):
            rows = []
            for seed in range(cfg.seed, cfg.seed + opt.panel["starts"]):
                group = [_trial(cfg, "shift" if f else "normal", seed, f) for f in opt.panel["forces"]]
                require(len({r["family"] for r in group}) == 1, "Tray resets differ across forces")
                rows.extend(group)
        else:
            scenes = ("normal", "shift") if opt.scene == "both" else (opt.scene,)
            seeds = SEEDS if opt.panel == "legacy" else (cfg.seed,)
            rows = [_trial(cfg, scene, s) for s in seeds for scene in scenes]
    finally:
        old.configure(previous)
    files = ["menagerie.json"]
    if opt.prediction != "off":
        files.extend(["home.npz", "thresholds.json"])
    if "mixed" in cfg.methods:
        files.append("rua.json")
    hashes = {k: sha256((assets.DATA / k).read_bytes()).hexdigest() for k in files}
    used = ["panda_lab/experiment.py", "playground/observed.py", "playground/arm.py",
            "playground/common.py", "playground/features.py", "playground/optic.py",
            "playground/practice.py", "playground/timeline.py", "playground/workbench.py"]
    if isinstance(opt.panel, dict):
        used.append("panda_lab/explore.py")
    if opt.prediction != "off":
        used.append("playground/predict.py")
    if "mixed" in cfg.methods:
        used.append("playground/cup_policy.py")
    return dict(trials=rows, evidence=dict(origin="mujoco", hz=25, assets=hashes,
                controllers=local_sources(*used),
                models={"state-JEPA": opt.prediction,
                        "Fast-RUA": "recorded" if "mixed" in cfg.methods else "off"}))


TASK = Task("panda", "franka-panda", "panda_lab", "cup.check", None,
            ("reuse", "inspect", "visual", "jepa", "raw_peak", "mixed"), Options, run)
