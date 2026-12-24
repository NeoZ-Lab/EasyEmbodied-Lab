"""Allowlisted local experiments. The browser never passes paths, Python or model parameters."""
from __future__ import annotations

from functools import lru_cache
from importlib.util import find_spec
from pathlib import Path
from time import perf_counter_ns

from ..config import read_config, require
from ..records import digest
from . import keys, lessons

STATIC = Path(__file__).resolve().parents[2] / "playground" / "static"
SCORES = ("0123432102431210", "0422024311224302", "3131412023234321", "4130030123302133", "1300443014204304")
DEMOS = {
    "piano": dict(melody=SCORES[0], step=8, block=6, slot=3),
    "panda": dict(seed=447, force=1.06)
}


class Lab:
    """A single simulation lane pair runs at a time. Loaded policies reset between lanes."""

    def __init__(self, *, piano=None, panda=None, gate=None, study=None, plan=None, ppo=None):
        from paths import DATA

        base = DATA / "playground"
        self.vendor = base / "vendor/three"
        self.packs = base / "assets/packs"
        self.geometry = {}
        if (piano or panda) and (self.vendor / "build/three.module.js").is_file() and (self.packs / "index.json").is_file():
            found = read_config(self.packs / "index.json")
            for key in ("piano", "home"):
                if key in found and (self.packs / (key + ".bin.gz")).is_file():
                    self.geometry[key] = found[key]
        self.students = {}
        self.arm = None
        self.methods = {}
        if piano:
            root = Path(piano)
            for name in (*keys.LEARNED, "dagger"):
                chunk = name == "chunk"
                if chunk and not find_spec("lerobot"):
                    continue
                group = root / ("act" if chunk else "dagger" if name == "dagger" else "compact")
                for seed in (17, 41, 83):
                    directory = group / f"{name}-{seed}" / "selected"
                    if (directory / "policy.json").is_file():
                        self.students.setdefault(name, {})[seed] = directory
            if "gru" in self.students:
                self.students["guard"] = self.students["gru"]
            if ppo:
                from ..piano_rl.policy import Actor
                from ..pianobc.prepare import checksum
                require(17 in self.students.get("gru", {}), "PPO requires the frozen GRU-17")
                base = self.students["gru"][17]
                for seed in (17, 41, 83):
                    path = Path(ppo) / f"ppo-{seed}.json"
                    if path.is_file():
                        actor = Actor(path, checksum(base / "policy.json"))
                        require(actor.seed == seed, "Unexpected actor seed")
                        self.students.setdefault("ppo", {})[seed] = path
                require("ppo" in self.students, "Missing PPO actors")
                for label in ("gru17", "clock", "rule"):
                    self.students[label] = {seed: base for seed in (17, 41, 83)}
            require(self.students, "No G1 policy found")
            self.methods["piano"] = [*self.students, *keys.RULES]
        if panda:
            from .cup import Arm
            self.arm = Arm(panda, gate, plan)
            self.methods["panda"] = list(self.arm.methods)
        self.study = read_config(study) if study else None
        if self.study is not None:
            expected = {row[0] for row in lessons.LABS} | {"piano", "panda", "amma", "rua", "planner"}
            groups = self.study.get("groups")
            require(isinstance(groups, dict) and groups and groups.keys() <= expected
                    and isinstance(self.study.get("sources"), dict), "Unknown or empty study")
            for value in groups.values():
                lessons.inspect_cards(value)
            if "charts" in self.study:
                lessons.check_charts(groups, self.study["charts"])
        require(self.methods or self.study, "Choose a simulation or a measured study")
        self.pages = lessons.pages(self.study, study)

    def examples(self):
        result = {}
        if self.arm:
            def arm_case(key, seed, force, a, b):
                result[key] = dict(task="panda", case=dict(seed=seed, force=force), methods=[a, b])
            arm_case("failure", 3099, .63, "joint", "threshold")
            if self.arm.gate:
                arm_case("gate", 5246, .7, "amma", "surface")
            if self.arm.plan:
                arm_case("planned", 6040, .56, "plan/depth/" + self.arm.plan["winner"], "depth")
        if "guard" in self.students:
            for label, notes, idx in (("repeat", SCORES[4], 4), ("other", "3013203302311430", 6)):
                result[label] = dict(task="piano", case=dict(melody=notes, step=8, block=0, slot=idx),
                                     methods=["gru", "guard"], seed=min(self.students["guard"]), mute=False)
        if "ppo" in self.students:
            for key, drop, block in (("dropped", 2, 0), ("blocked", None, 2)):
                case = dict(melody=SCORES[0], step=8, slot=4, block=block, drop=drop)
                result[key] = dict(task="piano", case=case, methods=["ppo", "gru17"],
                                   seed=min(self.students["ppo"]), mute=False)
        return result

    def catalog(self):
        initial = {}
        for task, names in self.methods.items():
            initial[task] = dict(task=task, case=DEMOS[task], methods=[names[0], "retry" if task == "piano" else "reuse"])
            if task == "piano":
                initial[task].update(seed=next(iter(self.students[names[0]])), mute=False)
        return dict(initial=initial, examples=self.examples(), methods=self.methods,
                    scores=SCORES if "piano" in initial else (), study=self.study,
                    seeds={name: sorted(models) for name, models in self.students.items()},
                    winner=self.arm.plan["winner"] if self.arm and self.arm.plan else None,
                    lessons=lessons.links(self.pages), packs=self.geometry)

    @lru_cache(maxsize=12)
    def student(self, name, seed):
        if name in keys.RULES:
            return None
        require(seed in self.students[name], "Missing frozen checkpoint for this training seed")
        if name in ("clock", "rule"):
            from ..piano_rl.evaluate import Control
            return Control(self.students[name][seed], name)
        if name == "ppo":
            from ..piano_rl import Policy
            return Policy(self.students["gru"][17], self.students["ppo"][seed])
        if name == "guard":
            from ..pianobc.guard import ReleaseGuard
            return ReleaseGuard(self.students[name][seed])
        from ..pianobc.policy import Policy
        return Policy(self.students[name][seed])

    def run(self, request):
        start = perf_counter_ns()
        require(isinstance(request, dict), "Expect one JSON object")
        task = request.get("task")
        require(type(task) is str and task in self.methods, "Unavailable task")
        fields = {"task", "case", "methods"} | ({"seed", "mute"} if task == "piano" else set())
        require(set(request) == fields and isinstance(request["case"], dict), "Unexpected parameters")
        methods = request["methods"]
        require(isinstance(methods, list) and len(methods) == 2
                and all(k in self.methods[task] for k in methods), "Choose two supported methods")
        if task == "piano":
            seed = request["seed"]
            require(type(seed) is int and seed in (17, 41, 83) and type(request["mute"]) is bool,
                    "Invalid G1 model settings")
            result = keys.play(request["case"], [(name, self.student(name, seed), request["mute"] and i == 0)
                                                for i, name in enumerate(methods)])
        else:
            result = self.arm.play(request["case"], methods)
        result.update(settings=request, author="ZZH", elapsed_ms=(perf_counter_ns() - start) / 1e6)
        result["fingerprint"] = digest([request, [(s["model"], s["result"]["start"],
                                      s["result"]["final"], s["result"]["ok"]) for s in result["sides"]]])
        return result
