"""Read native LeRobot demonstrations once. Preserve the original episode boundaries."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from .. import data
from ..config import require
from ..records import digest, encode
from .collection import PRIMARY, protocol, scores

TRAIN_VAL = ("train", "validation")


def checksum(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_bytes())


def write(path, obj):
    with Path(path).open("x", encoding="utf-8") as f:
        f.write(encode(obj) + "\n")


def read_partition(folder, split):
    """The learner sees only this partition. Match native rows against the recorder."""
    from lerobot.datasets.lerobot_dataset import LeRobotDataset

    runs = folder.parent / "runs"
    source = read(runs / "manifest.json")
    check = read(folder / "verified.json")
    expected = scores()
    require(encode(read(runs / "protocol.json")) == encode(protocol())
            and read(runs / "plan.json") == expected and source["plan_sha256"] == digest(expected)
            and digest(source) == check["collection_sha256"], "Unknown score split or modified collection")
    offset = data.FIRST_ONSET - 1
    require(check["source_tick_offset"] == offset, "Do not fit the shared warm-up")
    folder = folder / split
    meta = check["splits"][split]
    require(digest(read(folder / "meta/stats.json")) == meta["stats_sha256"], "Changed native statistics")
    ds = LeRobotDataset(f"local/piano-{split}", root=folder, video_backend="pyav")
    require(ds.fps == 25 and ds.features["observation.state"]["names"] == data.COLUMNS
            and ds.features["action"]["names"] == list(data.KEYS), "Wrong piano feature schema")
    rows = [r for r in source["episodes"] if r["split"] == split]
    require(len(rows) == len(expected[split]) * len(PRIMARY) == ds.num_episodes
            and len(ds) == meta["rows"], "Missing episodes or frames")
    x = np.empty((len(ds), len(data.COLUMNS)), dtype=np.float32)
    y = np.empty((len(ds), len(data.KEYS)), dtype=np.float32)
    ends, samples = [0], []
    loaded = None
    for ep, row in enumerate(rows):
        name = row["parent"]
        require(row["episode_index"] == ep and name == sorted(expected[split])[ep // len(PRIMARY)],
                "Missing parent or reordered episodes")
        if name != loaded:
            run_path = runs / row["run"]
            require(run_path.parent == runs and checksum(run_path) == row["run_sha256"],
                    "Modified expert record")
            run = read(run_path)
            require(run["manifest"]["config"] == data.recipe(expected[split][name]), "Wrong score")
            loaded = name
        trial = run["trials"][ep % len(PRIMARY)]
        obs, labels, _ = data.frames(trial)
        require(row["trial"] == trial["id"] and row["trajectory"] == digest([obs, labels]),
                "Incorrect reference episode")
        samples.append((obs[offset:-1], labels[offset:]))
        start = ends[-1]
        end = start + len(labels) - offset
        ends.append(end)
        for t, j in enumerate(range(start, end)):
            frame = ds[j]
            require(int(frame["episode_index"]) == ep and int(frame["frame_index"]) == t
                    and abs(float(frame["timestamp"]) - t / 25) < 1e-5, "Non-causal episode boundary")
            x[j], y[j] = frame["observation.state"].numpy(), frame["action"].numpy()
        a, b = samples[-1]
        require(np.array_equal(x[start:end], np.asarray(a, dtype=np.float32))
                and np.array_equal(y[start:end], np.asarray(b, dtype=np.float32)),
                "Native rows differ from expert demonstrations")
    require(ends[-1] == len(ds) and digest(samples) == meta["examples_sha256"],
            "Incomplete demonstration set")
    return (x, y, np.asarray(ends, dtype=np.int64)), meta


def prepare(folder, out):
    """Transfer train and validation only, e.g. to a separate CUDA PyTorch environment."""
    out.mkdir(parents=True, exist_ok=False)
    report = {"protocol": protocol(), "splits": {}}
    for split in TRAIN_VAL:
        (x, y, ends), meta = read_partition(folder, split)
        archive = out / f"{split}.npz"
        np.savez_compressed(archive, x=x, y=y, ends=ends)
        report["splits"][split] = dict(**meta, sha256=checksum(archive))
        print(f"{split}: {len(ends)-1} episodes, {len(y)} native LeRobot rows", flush=True)
    write(out / "prepared.json", report)


def arrays(folder, split):
    require(split in TRAIN_VAL, "Fitting is restricted to train and validation")
    metadata = read(folder / "prepared.json")
    archive = folder / f"{split}.npz"
    data_info = metadata["splits"][split]
    require(encode(metadata["protocol"]) == encode(protocol())
            and checksum(archive) == data_info["sha256"], "Unverified input to fit")
    with np.load(archive, allow_pickle=False) as arr:
        x, y, ends = arr["x"], arr["y"], arr["ends"]
    n = data_info["rows"]
    require(x.shape == (n, 32) and y.shape == (n, 5) and ends[0] == 0 and ends[-1] == n
            and len(ends) == data_info["episodes"] + 1 and (np.diff(ends) > 0).all()
            and np.isfinite(x).all() and np.isin(y, [0, 1]).all(), "Malformed piano arrays")
    return x, y, ends
