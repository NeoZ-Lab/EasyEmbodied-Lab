"""Build a reproducible archive of source or numerical evidence, with no installed assets."""
from __future__ import annotations

import argparse
from hashlib import sha256
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from ..jepa_study.bundle import CODE
from ..jepa_study.design import check, encode, file_hash

ROOT = Path(__file__).resolve().parents[2]
SOURCE = (*CODE, "tools/jepa_forecast.sh", "docs/jepa-forecast.md", "docs/jepa-forecast.zh-CN.md",
          "easyembodied/tests/test_jepa_forecast.py", *(f"easyembodied/jepa_forecast/{name}.py" for name in
          ("__init__", "__main__", "model", "sensors", "report", "card", "bundle")))
REFERENCE = ("protocol.json", "freeze.json", "heads.npz", "test.json",
             *(s + suffix for s in ("train", "validation") for suffix in (".json", ".npz", "-features.npz")))
FORECAST = ("protocol.json", "freeze.json", "heads.npz", "test.json", "test.npz", "embeddings.npz",
            "predictions.json", "predictions.npz", "measure-start.json", "future.json", "future.npz",
            "summary.json", "card.json")
INTRO = """# V-JEPA 2.1 · Future cup displacement

Author ZZH · [English](docs/jepa-forecast.md) · [简体中文](docs/jepa-forecast.zh-CN.md)

This package includes the early-feature study and its future displacement extension.
Unpack the evidence archive separately to check the numbers with Python and NumPy.
A new rollout requires external assets, a local checkpoint and an existing installation.

源码包包含早期表征实验及未来位移预测扩展。另行解压证据包后，可用 Python 和 NumPy 复算。
重新采集需要外部仿真资产、本地权重与已就绪的运行环境。
"""


def _read(root, name):
    src = root.resolve() / name
    check(src.resolve() == src and src.is_file() and src.is_relative_to(root.resolve()), "Bad archive source")
    return src.read_bytes()


def build(destination, evidence=None):
    if evidence:
        from .report import report
        ref, out = evidence
        report(ref, out, verify=True)
        files = {"reference/" + name: _read(ref, name) for name in REFERENCE}
        files.update({"forecast/" + name: _read(out, name) for name in FORECAST})
        check(all(k.endswith((".json", ".npz")) for k in files), "Only numerical evidence is permitted")
    else:
        files = {name: _read(ROOT, name) for name in SOURCE}
        files["README.md"] = INTRO.encode()
    hashes = {name: sha256(value).hexdigest() for name, value in files.items()}
    files["manifest.json"] = (encode(dict(author="ZZH", sha256=hashes)) + "\n").encode()
    with ZipFile(destination, "x") as archive:
        for name, data in sorted(files.items()):
            info = ZipInfo(name)
            info.external_attr = (0o100755 if name.endswith(".sh") else 0o100644) << 16
            archive.writestr(info, data, compress_type=ZIP_DEFLATED)
    with ZipFile(destination) as archive:
        check(sorted(archive.namelist()) == sorted(files) and all(archive.read(k) == v for k, v in files.items()),
              "Archive mismatch")
    return dict(sha256=file_hash(destination), entries=len(files), bytes=destination.stat().st_size)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--evidence", nargs=2, metavar=("REFERENCE", "FORECAST"), type=Path)
    args = parser.parse_args()
    print(encode(build(args.destination, args.evidence)))


if __name__ == "__main__":
    main()
