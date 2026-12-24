"""Reject swapped rows, post-decision inputs, outcome edits and cross-family reuse."""
from dataclasses import fields
import json
from math import dist, isfinite

from ..config import require
from ..panda import ACTIONS, Cup, Sample
from ..records import digest, local_sources
from .study import COST, SPLITS, cases, file_hash, label, manifest, read, row_key, utility


def validate(row):
    obs, signals, paths = row["observation"], row["signals"], row["outcomes"]
    require(set(obs) == {f.name for f in fields(Cup)} and obs["robot"] == "panda"
            and row["observation_sha256"] == digest(obs), "Causal input changed")
    require(row["tick"] == 72 and len(obs["history"]) == len(signals) == 19
            and len(row["monitor_ms"]) == 72 and min(row["monitor_ms"]) >= 0, "Invalid decision clock")
    require(0 <= obs["estimate_age"] <= 72 and len(obs["wrist_age"]) == len(obs["wrist_rgb332"]) == 2
            and all(0 <= x <= 72 for x in obs["wrist_age"]) and row["wrist_sha256"] == digest(
                obs["wrist_rgb332"]), "Invalid wrist window")
    for tick, (s, e) in enumerate(zip(obs["history"], signals, strict=True), 54):
        require(set(s) == {f.name for f in fields(Sample)} and s["tick"] == e["tick"] == tick
                and 0 <= e["origin"] == tick - 3 and e["threshold"] > 0
                and (s["cup_surface_m"] is not None) == (s["pixels"] > 0), "Invalid sensor window")
        raw = e["error"] / e["threshold"]
        require(isfinite(raw) and e["ratio"] == raw and e["legacy"] == round(min(6.0, raw), 3)
                and e["clipped"] == (raw > 6), "Prediction or censoring changed")
    a, b = [obs["history"][i]["cup_surface_m"] for i in (0, -1)]
    require(a and b and abs(obs["displacement_mm"] - dist(a[:2], b[:2]) * 1000) < 1e-9
            and obs["ratio"] == max(e["ratio"] for e in signals)
            and obs["prompt_peak"] == max(e["legacy"] for e in signals), "Unverified model inputs")
    require(set(paths) == set(ACTIONS), "Need both paired outcomes")
    for action, path in paths.items():
        require(path["start"] == row["start"] and type(path["ok"]) is bool
                and path["seconds"] == path["end"] / 25 and 72 < path["end"] <= COST["deadline_s"] * 25
                and path["check_ms"] >= 0 and path["fine_checks"] >= int(action == "inspect")
                and path["utility"] == utility(path, action), "Invalid outcome or intervention cost")
    require(row["label"] == label(paths), "Pair label changed")


def load_data(root, splits):
    """Training reads only train and validation; test is collected after selection."""
    spec = manifest(root)
    plan = spec["plan"]
    data = {}
    origins = {key: {} for key in ("family", "wrist_sha256", "start", "observation_sha256")}
    for split in splits:
        require(split in SPLITS, "Unknown split")
        meta = read(root / f"{split}.json")
        path = root / f"{split}.jsonl"
        require(meta["spec"] == digest(spec) and meta["split"] == split and meta["sha256"] == file_hash(path)
                and meta["collect"] == local_sources("easyembodied/intervention/collect.py"),
                "Dataset, protocol or collector mismatch")
        if split == "test":
            require(meta["frozen"] == file_hash(root / "fit/freeze.json"), "Model inventory differs")
        rows = []
        families = {}
        with path.open(encoding="utf-8") as stream:
            for line, (seed, force) in zip(stream, cases(plan, split), strict=True):
                row = json.loads(line)
                validate(row)
                panel = "novel" if force in plan["novel"] else "common"
                require(row["id"] == row_key(seed, force) and row["split"] == split and row["panel"] == panel
                        and row["reset_seed"] == seed and row["force_n"] == force
                        and ("frozen" in row) == (split == "test"), "Unexpected partition or sequence")
                require(families.setdefault(seed, row["family"]) == row["family"], "Mismatched reset")
                for key, seen in origins.items():
                    require(seen.setdefault(row[key], seed) == seed, f"Repeated {key} in other family")
                rows.append(row)
        require(meta["families"] == list(families.values()) and meta["cases"] == len(rows), "Partial collection")
        data[split] = rows
    return data
