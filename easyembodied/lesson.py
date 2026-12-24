"""Use the original read-once lesson. All choices precede outcome loading."""
from dataclasses import asdict, dataclass
from importlib.resources import files
from hashlib import sha256

from first_lab import evaluation, policy

from .config import Task, require
from .records import local_sources


@dataclass(frozen=True)
class Options:
    case: str = "all"

    def validate(self, methods, seed):
        require(seed == 0, "The lesson contains fixed episodes. Select a case instead of reseeding")
        require(self.case in ("all", *evaluation.IDS), "Unknown recorded case")
        if "geometry" in methods:
            require(self.case.startswith("g1-"), "geometry requires a single G1 case")
        return set(policy.Observation.__annotations__)


def explanation(method, obs):
    if method in ("mixed", "mask", "no_jepa"):
        return "recorded_votes", policy.combine(obs, mode=method)[1]
    if method in ("raw", "reverse", "blind"):
        return "recorded_votes", method
    if method == "jepa":
        return "recorded_score", "above" if obs.ratio > 1 else "below"
    return ("local" if method in ("mine", "custom") else "rule"), method


def run(cfg):
    if "mine" in cfg.methods:
        from first_lab.my_policy import choose as mine
    else:
        # The legacy planner requires a candidate even for reference-only runs.
        def mine(obs):
            return policy.MENUS[obs.robot][0]

    custom = []

    def before_labels(obs):
        if cfg.choose is not None:
            action = cfg.begin_episode()(obs)
            require(type(action) is str and action in policy.MENUS[obs.robot],
                    f"Expected one of {policy.MENUS[obs.robot]}, received {action!r}")
            custom.append(action)
        return mine(obs)

    case = cfg.parameters.case
    inputs, decisions, labels = evaluation.run(before_labels, case=None if case == "all" else case)
    trials = []
    for i, (key, obs) in enumerate(inputs.items()):
        if custom:
            decisions[key]["custom"] = custom[i]
        choices = {}
        for method in cfg.methods:
            source, reason = explanation(method, obs)
            choices[method] = dict(action=decisions[key][method], source=source, reason=reason)
        group = key.split("-")[0]
        paths = {a: dict(ok=p["ok"], end=p["end_frame"], seconds=p["end_frame"] / evaluation.HZ)
                 for a, p in labels[key].items()}
        trials.append(dict(id=key, group=group, family=evaluation.start_group(key), tick=546 if group == "g1" else 72,
                           observation=asdict(obs), decisions=choices, outcomes=paths))
    data = files("first_lab").joinpath("data")
    assets = {k: sha256(data.joinpath(k).read_bytes()).hexdigest()
              for k in ("inputs.json", "outcomes.json")}
    used = ["first_lab/evaluation.py", "first_lab/policy.py"]
    if "mine" in cfg.methods:
        used.append("first_lab/my_policy.py")
    return dict(trials=trials, evidence=dict(origin="recorded", hz=evaluation.HZ,
                controllers=local_sources(*used),
                assets=assets, models={"JEPA": "recorded", "Fast-RUA": "recorded"}))


TASK = Task("lesson", "panda+g1", "first_lab", "grasp.choice", None,
            ("base", "always", "jepa", "mixed", "raw", "reverse", "blind", "mask",
             "no_jepa", "mine", "geometry"), Options, run)
