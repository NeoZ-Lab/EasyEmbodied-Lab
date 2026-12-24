"""Create a source-only archive, or separately package one audited evidence directory."""
from __future__ import annotations

import argparse
from hashlib import sha256
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from .design import HERE, NATIVE, SPLITS, check, encode, file_hash

CODE = (
    "LICENSE", "paths/__init__.py", "tools/jepa_study.sh", "docs/jepa-study.md", "docs/jepa-study.zh-CN.md",
    "easyembodied/__init__.py", "easyembodied/config.py", "easyembodied/panda.py",
    "easyembodied/records.py", "easyembodied/tests/test_jepa_study.py",
    "panda_lab/__init__.py", "panda_lab/requirements.txt",
    "playground/__init__.py", "playground/cup_policy.py", "playground/plans.py",
    "playground/readiness.py", "playground/predict.py", "playground/spec.py", "playground/observed.py",
    *NATIVE,
    *(f"easyembodied/jepa_study/{name}" for name in (
        "__init__.py", "__main__.py", "audit.py", "bundle.py", "card.py", "collect.py", "convert.py",
        "design.py", "encoder.py", "page.py", "probe.py", "report.py", "viewer.html")),
)
EVIDENCE = (
    "card.json", "index.html", "summary.json", "protocol.json", "freeze.json", "heads.npz",
    "predictions.json", "replay-start.json", "outcomes.json",
    *(s + suffix for s in SPLITS for suffix in (".json", ".npz", "-features.npz")),
)
INTRO = """# Panda · V-JEPA 2.1

Author ZZH · [English](docs/jepa-study.md) · [简体中文](docs/jepa-study.zh-CN.md)

This source subset includes the paired Panda simulator and independent video study.
Use the linked guide to run or verify the study. Supply assets and weights separately.
The original EasyEmbodied Lab launchers outside this experiment are omitted.

本源码包包含 Panda 仿真分叉和独立视频实验。运行与核验见上方指南。
机器人资产和模型权重需单独准备。其余 EasyEmbodied Lab 入口不在此包内。
"""


def build(destination, evidence=None):
    if evidence:
        from .page import render
        from .report import report
        report(evidence, verify=True)
        check(render(evidence) == (evidence / "index.html").read_text(encoding="utf-8"),
              "Changed interactive page")
        items = {name: (evidence / name).read_bytes() for name in EVIDENCE}
    else:
        items = {name: (HERE.parents[1] / name).read_bytes() for name in CODE}
        items["README.md"] = INTRO.encode()
    hashes = {k: sha256(v).hexdigest() for k, v in items.items()}
    items["manifest.json"] = (encode(dict(author="ZZH", sha256=hashes)) + "\n").encode()
    with ZipFile(destination, "x") as bundle:
        for name, content in sorted(items.items()):
            info = ZipInfo(name)
            info.external_attr = (0o100755 if name.endswith(".sh") else 0o100644) << 16
            bundle.writestr(info, content, compress_type=ZIP_DEFLATED)
    with ZipFile(destination) as bundle:
        check(sorted(bundle.namelist()) == sorted(items)
              and all(bundle.read(k) == v for k, v in items.items()), "Archive validation failed")
    return dict(sha256=file_hash(destination), entries=len(items), bytes=destination.stat().st_size)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--evidence", type=Path)
    args = parser.parse_args()
    print(encode(build(args.destination, args.evidence)))


if __name__ == "__main__":
    main()
