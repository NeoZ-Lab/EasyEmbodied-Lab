"""Pack a portable NumPy verification subset or its separately authorized evidence."""
from __future__ import annotations

import argparse
from hashlib import sha256
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from ..config import require
from ..pianobc.prepare import checksum, read
from ..records import encode
from .design import SOURCE, verify
from .evaluate import SOURCES

CODE = set((
    "LICENSE", "docs/CC-BY-4.0.txt", "docs/piano-rl.md", "docs/piano-rl.zh-CN.md",
    "examples/piano_rl.py", "easyembodied/__init__.py", "easyembodied/config.py",
    "easyembodied/records.py", "easyembodied/tests/test_piano_rl.py",
    "easyembodied/pianobc/__init__.py", "easyembodied/pianobc/collection.py",
    "easyembodied/pianobc/prepare.py", "easyembodied/piano_rl/__init__.py",
    "easyembodied/piano_rl/__main__.py", "easyembodied/piano_rl/bundle.py",
    "easyembodied/piano_rl/replay.py",
    *SOURCE, *SOURCES,
))

INTRO = """# G1 · Event-driven PPO

Author ZZH · [English](docs/piano-rl.md) · [简体中文](docs/piano-rl.zh-CN.md)

This subset runs the actor and verifies a separate trusted evidence archive with Python 3.12
and NumPy 2.2.6. Extract the archives together and run the commands below. The full training
and simulation procedures and links to other lessons require a complete EasyEmbodied Lab checkout.

本子集可在 Python 3.12 和 NumPy 2.2.6 上加载策略及核验另行提供的可信实验记录。
将两个包解压到同一目录，再执行以下命令。重新训练、物理仿真及其他课程链接需完整项目及相应资产。

Original project code is covered by [MIT](LICENSE). Credit ZZH for original teaching material
under [CC BY 4.0](docs/CC-BY-4.0.txt). Keep the evidence local. This code bundle grants no
additional rights to redistribute weights, observations, model outputs or third-party assets.

原创代码采用 [MIT](LICENSE)，原创教材采用 [CC BY 4.0](docs/CC-BY-4.0.txt)，请署名 ZZH。
实验记录仅在本地使用。此代码包不额外授予权重、观测、模型输出或第三方资产的再分发许可。

```bash
python -B -m unittest discover -s easyembodied/tests
python -B -m easyembodied.piano_rl verify --base base --out study --workers 4
```
"""


def evidence(base, out):
    spec = verify(base, out)
    for rel in ("runs/plan.json", "runs/manifest.json", "compact/settings.json",
                "compact/models.json", "compact/gru-17/selected/policy.json",
                "compact/gru-17/selected/weights.npz"):
        yield "base/" + rel, base / rel
    items = ["plan.json", "freeze.json", "actors/settings.json", "evaluation.json", "summary.json", "card.json"]
    for seed in spec["seeds"]:
        items.extend([f"actors/ppo-{seed}.json", f"actors/rollouts-{seed}.jsonl"])
    for split in ("validation", "test", "deferred"):
        items.extend([split + ".json", split + "/design.json"])
        for name, witness in read(out / (split + ".json"))["cases"].items():
            require(name and all(c in "abcdefghijklmnopqrstuvwxyz0123456789-_" for c in name),
                    "Unexpected case name")
            rel = f"{split}/{name}.json.gz"
            require(checksum(out / rel) == witness, "Modified episode evidence")
            items.append(rel)
    for rel in items:
        yield "study/" + rel, out / rel


def build(archive, base=None, out=None):
    require(bool(base) == bool(out), "Pass both --base and --out for evidence")
    root = Path(__file__).resolve().parents[2]
    paths = dict(evidence(base, out)) if base else {rel: root / rel for rel in CODE}
    members = {} if base else {"README.md": INTRO.encode()}
    members.update((name, path.read_bytes()) for name, path in paths.items())
    hashes = {k: sha256(v).hexdigest() for k, v in members.items()}
    manifest = "evidence-manifest.json" if base else "source-manifest.json"
    members[manifest] = (encode(dict(author="ZZH", sha256=hashes)) + "\n").encode()
    with ZipFile(archive, "x") as bundle:
        for name, content in sorted(members.items()):
            info = ZipInfo(name)
            info.external_attr = 0o100644 << 16
            bundle.writestr(info, content, compress_type=ZIP_DEFLATED)
    with ZipFile(archive) as bundle:
        require(bundle.namelist() == sorted(members) and all(bundle.read(n) == blob
                for n, blob in members.items()), "Changed archive content")
    return dict(entries=len(members), sha256=checksum(archive), bytes=archive.stat().st_size)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    p.add_argument("--base", type=Path)
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    print(encode(build(args.archive, args.base, args.out)))
