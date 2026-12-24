"""One live CPU decision per lane. Both actions share the same MuJoCo branch point."""
from pathlib import Path
from time import perf_counter_ns

from ..amma.opportunity import fork
from ..config import require
from ..intervention import load_model, predict

LEARNED = ("joint", "surface", "pair", "jepa", "depth")
RULES = ("reuse", "inspect", "visual", "threshold")


class Arm:
    def __init__(self, folder, gate=None, plan=None):
        from panda_lab import assets, experiment
        assets.verify(assets.directory())
        experiment.configure()
        self.models = {k: load_model(Path(folder) / (k + ".json")) for k in LEARNED}
        require(all(m["view"] == k for k, m in self.models.items()), "Model name mismatch")
        self.methods = list(LEARNED + RULES)
        self.gate = self.plan = None
        self.planners = {}
        if gate:
            from ..amma.routing import load_gate
            self.gate = load_gate(gate, self.models)
            self.methods.extend(("amma", "amma_pair"))
        if plan:
            from .planner import load
            self.plan, self.planners = load(plan, self.gate, self.models)
            self.methods.extend(self.planners)

    def decide(self, cue, method):
        # This is one interactive request, without the batch experiment's shared quota.
        if method.startswith("plan/") and method in self.planners:
            from .planner import route
            return route(self.plan, self.models, cue, *self.planners[method])
        if method in ("amma", "amma_pair"):
            from ..amma.routing import route
            return route(self.models, self.gate, "surface" if method == "amma" else "depth",
                         cue, "adaptive", allowed=True)
        require(method in self.methods, "Unavailable cup method")
        start = perf_counter_ns()
        obs, rows, elapsed = cue.observed, [], None
        if method in ("threshold", "joint", "jepa", "pair"):
            obs, rows, elapsed = cue.query()
        if method in LEARNED:
            score = predict(self.models[method], obs)
        else:
            action = method
            if method in ("visual", "threshold"):
                value, limit = (obs.displacement_mm, 8) if method == "visual" else (obs.ratio, 1)
                action = "inspect" if value is None or value > limit else "reuse"
            score = dict(action=action)
        return dict(action=score["action"], source=method, output=score, queried=bool(rows),
                    ratio=obs.ratio, signals=rows, query_ms=elapsed,
                    ms=(perf_counter_ns() - start) / 1e6)

    def play(self, case, methods):
        require(set(case) == {"force", "seed"} and type(case["seed"]) is int and 0 <= case["seed"] <= 9999
                and type(case["force"]) in (int, float) and 0 <= case["force"] <= 1.5,
                "Expected a layout and one tray pulse")

        def commit(cue):
            return {k: self.decide(cue, method) for k, method in zip(("A", "B"), methods, strict=True)}

        row = fork(case["seed"], case["force"], commit, draw=True)
        sides = []
        paths = row["outcomes"]
        for k, method in zip(("A", "B"), methods, strict=True):
            decision = row["decisions"][k]
            path = paths[decision["action"]]
            model = self.models.get(decision["source"], {})
            sides.append(dict(method=method, model=model.get("sha256"),
                              frames=path["frames"], decision=decision,
                              result={k: v for k, v in path.items() if k != "frames"}))
        return dict(info=row["info"], observation=row["observation"], task="panda",
                    case=case, label=row["label"], sides=sides, focus=row["tick"], hz=25,
                    branches={a: {k: v for k, v in path.items() if k != "frames"} for a, path in paths.items()})
