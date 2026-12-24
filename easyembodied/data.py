"""Audit legacy NPZs and collect small, split-safe piano examples. Author ZZH."""
from __future__ import annotations

import argparse
from collections import defaultdict
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
from struct import Struct

from .config import EXAMPLES, read_config, require, resolve
from .piano import Keys, presses
from .records import digest, encode, execute

SPLITS = ("train", "validation", "test")
KEYS = ("C5", "D5", "E5", "F5", "G5")
MIDI = (72, 74, 76, 77, 79)
FIRST_ONSET = 32  # Scheduled score frame in the fixed-hand task, independent of measured hits.
STEPS = (6, 10)
CONDITIONS = ("clean", "delay2", "delay6")
FEEDBACK = ("angle_rad", "speed_rad_s", "finger_rad", "previous")
COLUMNS = ["step_ticks", "phase_ticks"] + [
    f"{field}_{key}" for field in ("current", "next", *FEEDBACK) for key in KEYS
]


def audit(folder):
    """Read the frozen state-v2/piano range. Never delete or reassign a source episode."""
    import numpy as np

    by_hash, rejected = defaultdict(list), []
    for key in range(1000, 1116):
        split = SPLITS[0 if key < 1080 else 1 if key < 1096 else 2]
        with np.load(folder / f"{key}.npz", allow_pickle=False) as obj:
            if not bool(obj["eligible"]):
                rejected.append(key)
                continue
            x, u = obj["x"], obj["u"]
            require(float(obj["dt"]) == .04 and len(u) > 0 and u.shape == (len(u), 10)
                    and x.shape == (len(u) + 1, 30), f"Misaligned legacy episode {key}")
            # Same signature as the original inventory. Byte order and shape matter.
            h = sha256()
            for a in (x, u):
                require(np.isfinite(a).all(), f"Nonfinite legacy episode {key}")
                h.update(repr((a.shape, str(a.dtype))).encode())
                h.update(a.tobytes(order="C"))
            by_hash[h.hexdigest()].append(dict(split=split, id=key, steps=len(u)))
    quarantine = {k: rows for k, rows in by_hash.items() if len(rows) > 1}
    keep = {s: [rows[0]["id"] for rows in by_hash.values()
                if len(rows) == 1 and rows[0]["split"] == s] for s in SPLITS}
    require(all(keep.values()), "No unique examples remain in one or more splits")
    return dict(source="state-v2/piano", unique=len(by_hash), keep=keep,
                quarantine=quarantine, ineligible=rejected, use="legacy diagnostics only")


def check_groups(groups):
    """A fixed split plan must be constant on every edge, hence every connected group."""
    owner = {}
    for split, tags in groups:
        require(split in SPLITS and tags, "Missing split or source family")
        for tag in tags:
            require(owner.setdefault(tag, split) == split,
                    f"Shared {tag[0]} across {owner[tag]} and {split}")


def melody_tags(parent, melody):
    """Conservative family keys for the 16-slot monophonic classroom score."""
    require(isinstance(melody, str) and len(melody) == 16 and set(melody) <= set("01234"),
            "Use 16 notes, each in 0..4")
    notes = [int(c) for c in melody]
    absolute = [MIDI[i] for i in notes]
    # Group the full melodic shape and also any pair with a shared six-note opening.
    # Uniform tempo changes preserve the interval sequence.
    def intervals(seq):
        return tuple(b - a for a, b in zip(seq, seq[1:]))

    return (("parent", parent), ("degree", intervals(notes)), ("pitch", intervals(absolute)),
            ("opening", intervals(notes[:6])))


def planned(plan):
    require(set(plan) == set(SPLITS) and all(isinstance(v, dict) and v for v in plan.values()),
            "Each of train, validation and test needs a nonempty parent-to-melody map")
    rows = [(s, name, melody) for s in SPLITS for name, melody in sorted(plan[s].items())]
    require(all(name.strip() for _, name, _ in rows), "Empty parent name")
    check_groups((s, melody_tags(name, m)) for s, name, m in rows)
    require(len({m for _, _, m in rows}) == len(rows), "Repeated melody")
    return rows


def state(obs):
    """Only the public two-note lookahead, measured feedback and previous intent."""
    require(set(obs) == set(Keys.__annotations__), "Unexpected policy inputs")
    step, phase = obs["step"], obs["phase"]
    require(type(step) is int and step in (6, 8, 10, 12)
            and type(phase) is int and 0 <= phase < step, "Invalid score time")
    values = [step, phase]
    for k in ("current", "next_key"):
        idx = obs[k]
        require(idx is None or type(idx) is int and 0 <= idx < 5, "Invalid note")
        values.extend(int(idx == j) for j in range(5))
    for k in FEEDBACK:
        v = obs[k]
        require(len(v) == 5 and all(type(n) in (int, float) and isfinite(n) for n in v),
                f"Invalid {k}")
        values.extend(v)
    return values


def frames(trial):
    """Verify the T+1 boundary stream before yielding the T supervised inputs and labels."""
    trace, endpoint = trial["streams"]["auto"], trial["outcomes"]["auto"]
    require(len(trace) == endpoint["end"] + 1 > 1 and set(trace[-1]) == {"observation"},
            "Missing terminal boundary or spurious final action")
    score = dict(trial["score"])
    start, step = min(score), trace[0]["observation"]["step"]
    actions, applied, onsets, obs = [], [], [], []
    for t, entry in enumerate(trace):
        sample = entry["observation"]
        require(sample["tick"] == t and presses(sample["previous"]) ==
                (actions[-1] if actions else (0,) * 5), f"Wrong pre-action boundary {t}")
        obs.append(state(sample))
        phase = (t + 1 - start) % step
        slot = t + 1 - phase
        require((sample["step"], sample["phase"], sample["current"], sample["next_key"]) ==
                (step, phase, score.get(slot), score.get(slot + step)), f"Incorrect score window {t}")
        if t < len(trace) - 1:
            actions.append(presses(entry["intent"]))
            applied.append(presses(entry["applied"]))
            onsets.extend([t + 1, note] for note in entry["onsets"])
    require(digest(actions) == endpoint["intended_sha256"]
            and digest(applied) == endpoint["action_sha256"] and onsets == endpoint["onsets"],
            "Actuator trace differs from the episode record")
    return obs, actions, applied


def recipe(melody):
    config = read_config("piano")
    config.update(methods=["auto"], seed=0, parameters=dict(
        melody=melody, steps=list(STEPS), conditions=list(CONDITIONS)))
    return config


def collect(out, plan):
    rows = planned(plan)
    out.mkdir(parents=True, exist_ok=False)
    (out / "plan.json").write_text(encode(plan) + "\n", encoding="utf-8")
    for i, (_, _, melody) in enumerate(rows):
        record = execute(resolve(recipe(melody)))
        (out / f"run-{i}.json").write_text(encode(record) + "\n", encoding="utf-8")
    index, _ = inspect(out)
    (out / "manifest.json").write_text(encode(index) + "\n", encoding="utf-8")
    return index


def inspect(folder):
    """Rebuild split membership and trial identities from original run records."""
    plan = read_config(str(folder / "plan.json"))
    groups, index = [], []
    batches = {s: [] for s in SPLITS}
    for i, (split, parent, melody) in enumerate(planned(plan)):
        path = folder / f"run-{i}.json"
        raw = path.read_bytes()
        run = json.loads(raw)
        require(run["manifest"]["config"] == recipe(melody) and run["evidence"]["hz"] == 25
                and run["evidence"]["midi"] == list(MIDI), "Unexpected expert recipe")
        run_sha = sha256(raw).hexdigest()
        seen = set()
        for trial in run["trials"]:
            obs, actions, applied = frames(trial)
            step = obs[0][0]
            require(trial["score"] == [[FIRST_ONSET + j * step, int(n)] for j, n in enumerate(melody)],
                    "Stored score differs from the requested melody")
            delay = {"clean": 0, "delay2": 2, "delay6": 6}[trial["group"]]
            require(trial["disturbance"] == ([[trial["score"][3][0], delay]] if delay else []),
                    "Incorrect actuator schedule")
            require((step, trial["group"]) not in seen, "Repeated tempo/condition")
            seen.add((step, trial["group"]))
            fingerprint = digest([obs, actions])
            # A rest pose is shared by unrelated songs. Couple the reset to the actual score.
            root = digest([trial["start"], trial["score"]])
            groups.append((split, (*melody_tags(parent, melody), ("reset+score", root),
                                   ("trajectory", fingerprint))))
            blocked = sum(x != y for x, y in zip(actions, applied))
            index.append(dict(split=split, episode_index=len(batches[split]), run=path.name,
                              run_sha256=run_sha, trial=trial["id"], parent=parent,
                              root=root, trajectory=fingerprint, steps=len(actions), blocked=blocked))
            batches[split].append((obs[:-1], actions))
        require(seen == {(s, c) for s in STEPS for c in CONDITIONS}, "Incomplete collection panel")
    check_groups(groups)
    return dict(plan_sha256=digest(plan), episodes=index, hz=25, expert="auto"), batches


def playing(batches, first_onset=FIRST_ONSET):
    """Keep request t if the upcoming actuation at t+1 is on or after the first score slot."""
    offset = first_onset - 1
    result = {}
    for split, episodes in batches.items():
        result[split] = []
        for x, u in episodes:
            require(0 <= offset < len(x) == len(u), "Empty or misaligned playing interval")
            result[split].append((x[offset:], u[offset:]))
    return result


def overlap(batches, offset=0):
    """Count each query occurrence once against earlier partitions. Never span episodes."""
    row = Struct(f"<{len(COLUMNS) + len(KEYS)}f").pack
    summary = {}
    for width in (1, 16):
        references = {}
        for split in SPLITS:
            windows = []
            for x, u in batches[split]:
                rows = [row(*obs, *act) for obs, act in zip(x, u, strict=True)]
                windows.extend((offset + t, tuple(rows[t + 1 - width:t + 1]))
                               for t in range(width - 1, len(rows)))
            for ref, observed in references.items():
                ends = [t for t, window in windows if window in observed]
                pair = summary.setdefault(f"{split}_vs_{ref}", {})
                pair[f"steps_{width}"] = dict(matches=len(ends), total=len(windows),
                                              last_source_tick=max(ends, default=None))
            references[split] = {window for _, window in windows}
    return summary


def export(folder, out):
    """Use the upstream writer and reader. A train-only dataset owns the training statistics."""
    import numpy as np
    from lerobot.datasets.lerobot_dataset import LeRobotDataset

    index, raw = inspect(folder)
    require(index == json.loads((folder / "manifest.json").read_bytes()), "Collection changed after capture")
    batches = playing(raw)
    offset = FIRST_ONSET - 1
    report = dict(collection_sha256=digest(index), first_onset=FIRST_ONSET, source_tick_offset=offset,
                  overlap=dict(raw=overlap(raw), playing=overlap(batches, offset)), splits={})
    out.mkdir(parents=True, exist_ok=False)
    columns = {"observation.state": COLUMNS, "action": list(KEYS)}
    for split, episodes in batches.items():
        features = {k: dict(dtype="float32", shape=(len(names),), names=names)
                    for k, names in columns.items()}
        repo_id = f"local/piano-{split}"
        target = out / split
        ds = LeRobotDataset.create(repo_id, fps=25, features=features, robot_type="g1", root=target,
                                   use_videos=False, video_backend="pyav")
        expected = []
        try:
            for i, (observations, intents) in enumerate(episodes):
                for t, (x, u) in enumerate(zip(observations, intents, strict=True)):
                    frame = {"observation.state": np.asarray(x, dtype=np.float32),
                             "action": np.asarray(u, dtype=np.float32)}
                    expected.append((i, t, frame))
                    ds.add_frame({**frame, "task": "Play the right-hand score"})
                ds.save_episode()
        finally:
            ds.finalize()
        data = LeRobotDataset(repo_id, root=target, video_backend="pyav")
        require(len(data) == len(expected) and data.num_episodes == len(episodes), "Missing native rows")
        for j, (i, t, frame) in enumerate(expected):
            item = data[j]
            require(int(item["episode_index"]) == i and int(item["frame_index"]) == t
                    and abs(float(item["timestamp"]) - t / 25) < 1e-5, "Incorrect clock or episode")
            for k in columns:
                np.testing.assert_array_equal(item[k].numpy(), frame[k])
        for k in columns:
            values = np.asarray([frame[k] for _, _, frame in expected], dtype=np.float64)
            for key, stat in (("mean", values.mean(axis=0)), ("std", values.std(axis=0))):
                np.testing.assert_allclose(data.meta.stats[k][key], stat, rtol=1e-5, atol=1e-6)
        # LeRobot can write statistic keys in different orders. Hash their canonical values.
        stats = json.loads((target / "meta/stats.json").read_bytes())
        report["splits"][split] = dict(repo_id=repo_id, episodes=len(episodes), rows=len(expected),
                                       raw_rows=sum(len(x) for x, _ in raw[split]),
                                       examples_sha256=digest(episodes), stats_sha256=digest(stats))
    (out / "verified.json").write_text(encode(report) + "\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="op", required=True)
    for op in ("audit", "collect", "export"):
        command = commands.add_parser(op)
        command.add_argument("--out", type=Path, required=True, help="A new directory")
        if op == "collect":
            command.add_argument("--plan", type=Path, default=EXAMPLES / "collection.json")
        else:
            command.add_argument("--source", type=Path, required=True)
    args = parser.parse_args()
    if args.op == "audit":
        summary = audit(args.source)
        args.out.mkdir(parents=True, exist_ok=False)
        (args.out / "audit.json").write_text(encode(summary) + "\n", encoding="utf-8")
        print("Unique pairs", summary["unique"], "Retained", {s: len(v) for s, v in summary["keep"].items()})
    elif args.op == "collect":
        summary = collect(args.out, read_config(str(args.plan)))
        print("Expert episodes", len(summary["episodes"]))
    else:
        print(encode(export(args.source, args.out)))


if __name__ == "__main__":
    main()
