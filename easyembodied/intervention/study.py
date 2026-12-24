"""Preregister the grouped design and define costs independently of fitted choices."""
from hashlib import sha256
from math import isfinite
from pathlib import Path

from ..config import EXAMPLES, read_config, require
from ..panda import ACTIONS, SEEDS
from ..records import digest, encode, local_sources

SPLITS = ("train", "validation", "test")
VIEWS = ("depth", "jepa", "pair", "surface", "joint")
PLAN = EXAMPLES / "intervention.json"
COST = dict(deadline_s=64.0, second=0.004, check=0.025, realign=0.005, violation=0.04)
ORIGIN = ("easyembodied/panda.py", "panda_lab/experiment.py", "panda_lab/explore.py",
          "playground/practice.py", "playground/observed.py", "playground/arm.py",
          "playground/optic.py", "playground/features.py", "playground/common.py",
          "playground/workbench.py", "playground/predict.py", "playground/timeline.py",
          "panda_lab/data/menagerie.json", "panda_lab/data/home.npz", "panda_lab/data/thresholds.json")


def charged(path):
    return path["seconds"] if path["ok"] else COST["deadline_s"]


def utility(path, action):
    """Utility before the cost of deciding. Wall times are logged separately."""
    require(action in ACTIONS, "Expected reuse or inspect")
    return (int(path["ok"]) - COST["second"] * charged(path)
            - COST["check"] * (action == "inspect")
            - COST["realign"] * path["realigns"] - COST["violation"] * path["violations"])


def label(paths):
    a, b = (paths[name] for name in ACTIONS)
    return dict(delta=utility(b, "inspect") - utility(a, "reuse"),
                rescue=int(b["ok"] and not a["ok"]), harm=int(a["ok"] and not b["ok"]),
                seconds=charged(a) - charged(b),
                both_saved_s=a["seconds"] - b["seconds"] if a["ok"] and b["ok"] else None)


def protocol(config):
    """Half-open ranges keep force variants and all descendants in their parent group."""
    require(set(config) == {*SPLITS, "forces", "novel", "fit_seeds", "epochs", "bootstrap"},
            "Unexpected intervention plan fields")
    seen = set(SEEDS) | set(range(900, 912)) | set(range(1000, 1116)) | {19}
    for key in SPLITS:
        pair = config[key]
        require(type(pair) is list and len(pair) == 2 and all(type(x) is int for x in pair)
                and 0 <= pair[0] < pair[1] <= 100000, f"Invalid {key} bounds")
        ids = set(range(*pair))
        require(not ids & seen, f"{key} reuses an earlier layout")
        seen.update(ids)
    for key in ("forces", "novel"):
        xs = config[key]
        require(type(xs) is list and 1 <= len(xs) <= 9 and all(
            type(x) in (float, int) and isfinite(x) and 0 <= x <= 1.5 for x in xs)
            and len(set(xs)) == len(xs), "Invalid tray force")
    require(len(config["forces"]) >= 2 and 0 in config["forces"]
            and not set(config["forces"]) & set(config["novel"]), "A normal and held-out forces are required")
    seeds = config["fit_seeds"]
    require(isinstance(seeds, list) and len(seeds) > 0 and all(type(x) is int and 0 <= x < 2**31 for x in seeds)
            and len(set(seeds)) == len(seeds), "Invalid training seeds")
    for name in ("epochs", "bootstrap"):
        require(type(config[name]) is int and config[name] >= 1, f"Invalid {name}")
    return dict(schema=1, plan=config, utility=COST, views=list(VIEWS), sources=local_sources(*ORIGIN),
                opportunity=72, hz=25, action_order=list(ACTIONS), family="reset_sha256",
                selection="maximum mean validation utility, ties by lower seed then earlier epoch",
                primary="joint", reference="visual", bootstrap_unit="family",
                checks=[10, "every 10 epochs and last"], model="MLP with two hidden SiLU layers",
                targets=["delta", "rescue", "harm", "seconds", "realigns", "violations"])


def write(path, obj):
    with Path(path).open("x", encoding="utf-8") as f:
        f.write(encode(obj) + "\n")


def read(path):
    return read_config(str(path))


def file_hash(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def register(root, config=PLAN):
    spec = protocol(read(config))
    root.mkdir(parents=True, exist_ok=False)
    write(root / "manifest.json", spec)
    return spec


def manifest(root):
    spec = read(root / "manifest.json")
    require(spec == protocol(spec["plan"]), "The registered protocol, costs or physical sources changed")
    return spec


def cases(plan, split):
    forces = plan["forces"] + (plan["novel"] if split == "test" else [])
    return [(seed, force) for seed in range(*plan[split]) for force in forces]


def row_key(seed, force):
    return f"pulse-{seed}-{force}"
