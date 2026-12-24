"""Package source or numerical evidence. Private videos and posters stay in the raw run."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from paths import CODE
from .run import MODELS, SOURCES, check, file_sha

SOURCE = (*SOURCES, "LICENSE", "paths/__init__.py", "paths/legacy.py", "paths/relocations.json",
          "libero_lab/__init__.py", "libero_lab/audit.py", "libero_lab/monitor.py",
          "libero_lab/budget.py", "libero_lab/pro_layout.py",
          "libero_lab/requirements-sim.txt", "inference/requirements.txt", "inference/__init__.py", "inference/wire.py",
          "inference/prepare.py", "docs/pi-study.md", "docs/pi-study.zh-CN.md", "easyembodied/__init__.py",
          "easyembodied/pi_study/__init__.py", "easyembodied/pi_study/report.py", "easyembodied/pi_study/bundle.py",
          "easyembodied/tests/test_pi_study.py")
INTRO = """# OpenPI · LIBERO Spatial

Author ZZH · [English](docs/pi-study.md) · [简体中文](docs/pi-study.zh-CN.md)

Use the guide to audit a separate evidence package with Python and NumPy.
Fresh rollouts require an existing local installation with models, native assets and two Python environments.
This subset contains the independent study and the EasyEmbodied Lab modules it calls.

解压独立的记录包后，按上方指南用 Python 和 NumPy 复算。
重新闭环需要已有的模型、仿真资产与两套本地 Python 环境。
源码包仅保留本实验与它调用的 EasyEmbodied Lab 模块。
"""


def recorded(root):
    env = dict(os.environ, EMBODIED_DATA=str(root / "raw"), CUDA_VISIBLE_DEVICES="")
    subprocess.run([sys.executable, "-B", "-m", "easyembodied.pi_study.report", "offline"],
                   cwd=CODE, env=env, check=True)
    episodes = json.loads((root / "summary.json").read_text(encoding="utf-8"))["episodes"]
    yield from ("design.json", "card.json", "summary.json", *(m + ".json" for m in MODELS))
    for item in episodes:
        uid = item["episode"]
        yield f"replays/{uid}.json"
        yield f"raw/experiments/{uid}/report.json"
        for t in (0, 20):
            yield f"witness/{uid}-{t}.npz"
        for name in ("meta.json", "trace.jsonl", "features.npz"):
            yield f"raw/episodes/{uid}/{name}"


def build(path, evidence=None):
    root = evidence.resolve() if evidence else CODE
    files = {}
    for name in recorded(root) if evidence else SOURCE:
        if evidence:
            check(Path(name).suffix in (".json", ".jsonl", ".npz"), "Only numerical evidence can be exported")
        src = root / name
        check(src.resolve() == src and src.is_file() and src.is_relative_to(root), "Expected a local regular file")
        files[name] = src.read_bytes()
    if not evidence:
        files["README.md"] = INTRO.encode()
    manifest = dict(author="ZZH", sha256={k: sha256(v).hexdigest() for k, v in files.items()})
    files["manifest.json"] = (json.dumps(manifest, sort_keys=True) + "\n").encode()
    with ZipFile(path, "x") as archive:
        for name, data in sorted(files.items()):
            info = ZipInfo(name)
            info.external_attr = (0o100755 if name.endswith(".sh") else 0o100644) << 16
            archive.writestr(info, data, compress_type=ZIP_DEFLATED)
    with ZipFile(path) as archive:
        check(sorted(archive.namelist()) == sorted(files)
              and all(archive.read(k) == v for k, v in files.items()), "Archive mismatch")
    return dict(sha256=file_sha(path), entries=len(files), bytes=path.stat().st_size)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--evidence", type=Path)
    args = parser.parse_args()
    print(json.dumps(build(args.destination, args.evidence)))


if __name__ == "__main__":
    main()
