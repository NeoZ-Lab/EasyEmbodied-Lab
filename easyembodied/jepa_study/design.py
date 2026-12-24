"""The design and lightweight evidence checks need only the standard library."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path

SPLITS = {"train": (7010, 7090), "validation": (7100, 7124), "test": (7200, 7248)}
DEVELOPMENT = (0., .55, .64, .70, .75, .86, 1.06)
HELD_OUT = (0., .58, .665, .69, .72, .78, .94, 1.06)
EARLY = (51, 54, 57, 60)
LATE = (51, 58, 65, 72)
TICKS = tuple(sorted(set(EARLY + LATE)))
SIZE = 144
EYE = (.592, .200, .55)
HALF_WIDTH = .255
RIDGES = (.0001, .001, .01, .1, 1., 10., 100.)
VIEWS = ("video", "last", "late", "pixels", "motion", "depth")
REVERSED = "reversed"
MODEL_SHA = "7c38cab7a53cba84fbeb43040575f7018a5ef73e2685eaa74e3f8f12637d1580"
NATIVE = ("panda_lab/assets.py", "panda_lab/data/menagerie.json", "panda_lab/experiment.py",
          "panda_lab/explore.py", "playground/arm.py", "playground/common.py",
          "playground/features.py", "playground/optic.py", "playground/practice.py",
          "playground/timeline.py", "playground/workbench.py")
HERE = Path(__file__).resolve().parent


def check(ok, message):
    if not ok:
        raise ValueError(message)


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))


def digest(obj):
    return sha256(encode(obj).encode()).hexdigest()


def file_hash(path):
    h = sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write(path, data):
    with Path(path).open("x", encoding="utf-8") as out:
        out.write(encode(data) + "\n")


def pairs(split):
    lo, hi = SPLITS[split]
    forces = HELD_OUT if split == "test" else DEVELOPMENT
    return [(s, f) for s in range(lo, hi) for f in forces]


def views(test=False):
    out = dict(video=EARLY, last=(EARLY[-1],) * 4, late=LATE)
    if test:
        out[REVERSED] = EARLY[::-1]
    return out


def plan():
    return dict(
        schema=1, author="ZZH", development_only=[7000, 7001],
        reset_half_open={k: list(v) for k, v in SPLITS.items()},
        train_validation_N=list(DEVELOPMENT), test_N=list(HELD_OUT),
        hz=25, fork=72, views={k: list(v) for k, v in views(True).items()},
        camera=dict(eye_m=list(EYE), half_width=HALF_WIDTH, pixels=SIZE, geom_groups=[0]),
        outcome="reuse fails the complete household task", action="inspect when score >= 0.5",
        primary="mean test Brier(video) - Brier(pixels), paired by reset",
        diagnostics=["reverse the early clip under the frozen video head",
                     "repeat tick 60 four times and refit", "refit with a later window ending at 72",
                     "RGB change magnitude", "visible depth centroid displacement"],
        controls=list(VIEWS), ridges=list(RIDGES), fit="centered ridge, mean train norm squared = 1",
        selection="minimum validation Brier per view, ties favor larger ridge",
        bootstrap=dict(unit="reset", draws=4000, seed=1386, percentiles=[2.5, 97.5]),
        encoder="V-JEPA 2.1 ViT-g/384, frozen target_encoder, spatial means of two tubelets",
        checkpoint_sha256=MODEL_SHA,
        sources={**{p: file_hash(HERE.parents[1] / p) for p in NATIVE},
                 **{p: file_hash(HERE / p) for p in ("design.py", "collect.py")}})


def register(root):
    root.mkdir(parents=True, exist_ok=True)
    spec = plan()
    write(root / "protocol.json", spec)
    return spec


def protocol(root):
    spec = read(root / "protocol.json")
    check(spec == plan(), "Design, simulator or capture sources differ from registration")
    return spec


def verify_data(root, split):
    spec = protocol(root)
    meta = read(root / f"{split}.json")
    check(meta["protocol"] == digest(spec) and meta["split"] == split, "Wrong split or protocol")
    check(file_hash(root / f"{split}.npz") == meta["data"], "Observation file changed")
    rows = meta["rows"]
    check([(r["seed"], r["force_N"]) for r in rows] == pairs(split), "Missing or reordered cases")
    families = {}
    for row in rows:
        same = families.setdefault(row["seed"], (row["family"], row["first_frame"]))
        check(same == (row["family"], row["first_frame"]), "Reset varied across forces")
        check(("outcomes" in row) == (split != "test"), "Unexpected label visibility")
    check(len({v[0] for v in families.values()}) == len(families), "Duplicate physical reset")
    return meta


def verify_groups(splits):
    seen, clips = set(), set()
    for split in splits:
        groups = {row["family"] for row in split["rows"]}
        videos = {row["early_clip"] for row in split["rows"]}
        check(not seen.intersection(groups), "Physical reset in multiple splits")
        check(not clips.intersection(videos), "Exact early clip in multiple splits")
        seen.update(groups)
        clips.update(videos)
