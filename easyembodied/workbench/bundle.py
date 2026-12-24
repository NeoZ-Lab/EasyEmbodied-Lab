"""Portable, checksum-bound student weights only. No meshes, datasets, RUA or credentials."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from ..amma.routing import load_gate
from ..config import read_config, require
from ..intervention import load_model
from ..intervention.study import VIEWS, file_hash
from ..pianobc.collection import SEEDS
from ..records import encode, digest
from . import planner

PLAN_FILE = "amma/planning/frozen.json"
ACTORS = {s: f"piano-rl/actors/ppo-{s}.json" for s in SEEDS}

PIANO = {"mlp": "compact", "gru": "compact", "score_gru": "compact", "dagger": "dagger", "chunk": "act"}
NOTE = """# EasyEmbodied Lab · CPU policy bundle

Author ZZH · Simulation only · 仅限仿真

Use a matching local checkout with simulator assets installed separately.
The three seed sets were selected before the final tests. ACT requires LeRobot.
See docs/phase4.md for environment setup. Use the recorded model hashes to
distinguish a frozen policy from a new training run.

需另备对应代码和仿真资产。此包保留独立测试前选定的三个训练种子。
ACT 依赖 LeRobot。安装与复现见 docs/phase4.zh-CN.md。重新训练可能产生不同的权重。

The optional routing tables contain aggregated simulation statistics, stored
decisions and metering. No further remote requests are made. To use them add
--plan "$BUNDLE/amma/planning/frozen.json" if the file is present.
若包中含有调度表，可加上 --plan "$BUNDLE/amma/planning/frozen.json"。
表内只有实验汇总、调用计量与已存选择等信息，使用时不请求在线模型。

With the optional three PPO actors, use --ppo "$BUNDLE/piano-rl/actors".
The underlying skill remains GRU-17. No SB3 dependency is needed for evaluation.
含三份 PPO 权重时，可以加上 --ppo "$BUNDLE/piano-rl/actors"。推理无需安装 SB3。
Local evaluation copy. No separate reuse grant for model outputs or weights.
本地评测副本。模型输出和权重在此不另作授权。

From the checkout point BUNDLE at this extracted folder.
在项目根目录执行，把 BUNDLE 设为此文件所在的解压目录。

```bash
python -B -m easyembodied.workbench --piano "$BUNDLE/piano" \
    --panda "$BUNDLE/panda/v1/fit" --gate "$BUNDLE/amma/cpu/gate.json"
```
"""


def paths():
    for kind, group in PIANO.items():
        for seed in SEEDS:
            base = f"piano/{group}/{kind}-{seed}/selected"
            weights = ("config.json", "model.safetensors") if kind == "chunk" else ("weights.npz",)
            yield base, weights


def inventory(root):
    content = {"README.md": NOTE.encode()}
    for base, files in paths():
        folder = root / base
        saved = read_config(folder.parents[1] / "models.json")["models"][folder.parent.name]["selected"]
        model = read_config(folder / "policy.json")
        require(saved == file_hash(folder / "policy.json") and set(model["files"]) == set(files),
                "Selection changed")
        hashes = dict(model["files"], **{"policy.json": saved, "probe.json": model["probe_sha256"]})
        for name, wanted in hashes.items():
            data = (folder / name).read_bytes()
            require(sha256(data).hexdigest() == wanted, "Changed keyboard weights or probes")
            content[base + "/" + name] = data
    fit = root / "panda/v1/fit"
    index = read_config(fit / "freeze.json")["models"]
    models = {}
    for key in VIEWS:
        path = fit / (key + ".json")
        require(index[key] == file_hash(path), "Changed arm checkpoint")
        models[key] = load_model(path)
        content[path.relative_to(root).as_posix()] = path.read_bytes()
    path = root / "amma/cpu/gate.json"
    gate = load_gate(path, models)
    require(read_config(path.parent / "hashes.json")["gate.json"] == file_hash(path), "Changed gate")
    content[path.relative_to(root).as_posix()] = path.read_bytes()
    if (root / PLAN_FILE).is_file():
        planner.load(root / PLAN_FILE, gate, models)
        content[PLAN_FILE] = (root / PLAN_FILE).read_bytes()
    if (root / "piano-rl/actors").is_dir():
        parent = sha256(content["piano/compact/gru-17/selected/policy.json"]).hexdigest()
        for seed, name in ACTORS.items():
            path = root / name
            spec = read_config(path)
            saved = spec.pop("sha256")
            require(spec["seed"] == seed and spec["base"] == parent and saved == digest(spec),
                    "Actor or frozen GRU changed")
            content[name] = path.read_bytes()
    return content


def build(root, out):
    data = inventory(root)
    manifest = {name: sha256(value).hexdigest() for name, value in data.items()}
    data["manifest.json"] = (encode(dict(author="ZZH", files=manifest)) + "\n").encode()
    out.parent.mkdir(exist_ok=True, parents=True)
    with ZipFile(out, "x") as bundle:
        for name in sorted(data):
            bundle.writestr(ZipInfo(name), data[name], compress_type=ZIP_DEFLATED)
    verify(out)


def verify(path):
    allowed = {"manifest.json", "README.md", "amma/cpu/gate.json"}
    allowed.update("panda/v1/fit/" + name + ".json" for name in VIEWS)
    for base, files in paths():
        allowed.update(base + "/" + name for name in (*files, "policy.json", "probe.json"))
    with ZipFile(path) as bundle:
        names = bundle.namelist()
        if set(names).intersection(ACTORS.values()):
            allowed.update(ACTORS.values())
        if PLAN_FILE in names:
            allowed.add(PLAN_FILE)
        require(len(names) == len(allowed) and set(names) == allowed, "Unexpected archive contents")
        require(all(x.file_size <= 4 * 1024**2 for x in bundle.infolist()), "Oversized member")
        actual = {name: sha256(bundle.read(name)).hexdigest() for name in names if name != "manifest.json"}
        require(json.loads(bundle.read("manifest.json")) == dict(author="ZZH", files=actual),
                "Model package checksum mismatch")
    print("Verified", len(allowed), "entries · archive SHA256", file_hash(path))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, help="Study root. Omit to verify a previously built ZIP.")
    parser.add_argument("archive", type=Path)
    args = parser.parse_args(argv)
    if args.root:
        build(args.root, args.archive)
    else:
        verify(args.archive)


if __name__ == "__main__":
    main()
