"""Deterministic source archive or compact, independently replayable study evidence. Author ZZH."""
from __future__ import annotations

import argparse
from hashlib import sha256
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from ..config import require
from ..records import encode
from .lesson import render
from .report import FILES, OUTPUTS
from .study import SOURCES, file_hash

# No recursive directory copies. The only binary here is ZZH's small CPU state predictor.
SOURCE = (
    "LICENSE", "paths/__init__.py", "docs/rua-study.md", "docs/rua-study.zh-CN.md",
    "easyembodied/__init__.py", "easyembodied/config.py", "easyembodied/records.py",
    "easyembodied/intervention/__init__.py", "easyembodied/intervention/model.py",
    "easyembodied/tests/test_rua_study.py", "easyembodied/tests/test_rua_local.py",
    "panda_lab/__init__.py", "panda_lab/assets.py", "panda_lab/requirements.txt",
    "playground/__init__.py", "playground/plans.py", "playground/readiness.py", "playground/spec.py",
    *SOURCES,
    *("easyembodied/rua_study/" + name for name in (
        "__init__.py", "__main__.py", "audit.py", "bundle.py", "cards.py", "report.py", "lesson.py",
        "lesson.html", "requirements-inference.txt")),
)
EVIDENCE = (*FILES, *OUTPUTS, "hashes.json")
README = """# Panda · Fast-RUA

Author ZZH · [English](docs/rua-study.md) · [简体中文](docs/rua-study.zh-CN.md)

This subset of EasyEmbodied Lab includes the frame-72 experiment, a CPU state predictor by ZZH
and the local worker. Supply robot files and Fast-RUA weights separately for fresh runs.
Extract the matching evidence ZIP alongside this source tree to read the saved lesson.
Open `lesson.html` offline or use the commands below. The first command works with source alone.

这是 EasyEmbodied Lab 的独立子集，包含第 72 帧决策实验、ZZH 的 CPU 状态预测器及本地模型进程。
重新采集和推理时，请另备机器人文件与 Fast-RUA 权重。将配套实测凭据压缩包解压到源码根目录，
即可离线打开 `lesson.html` 或使用下方命令。第一条命令只需源码。

```bash
python3 -B -S -m unittest easyembodied.tests.test_rua_local easyembodied.tests.test_rua_study
python3 -B -S -m easyembodied.rua_study verify --out run
python3 -B -S -m easyembodied.rua_study case --out run --index 2
python3 -B -S -m easyembodied.rua_study case --out run --index 2 --reveal
```
"""


def build(destination, evidence=None):
    if evidence is None:
        base = Path(__file__).resolve().parents[2]
        contents = {name: (base / name).read_bytes() for name in SOURCE}
        contents["README.md"] = README.encode()
        manifest = "source-files.json"
    else:
        _, page = render(evidence, "en")  # Recomputes the report and checks the saved hashes.
        contents = {"run/" + name: (evidence / name).read_bytes() for name in EVIDENCE}
        contents["lesson.html"] = page.encode()
        manifest = "evidence-files.json"
    hashes = {name: sha256(data).hexdigest() for name, data in contents.items()}
    contents[manifest] = (encode(dict(author="ZZH", sha256=hashes)) + "\n").encode()
    with ZipFile(destination, "x") as archive:
        for name, data in sorted(contents.items()):
            item = ZipInfo(name)
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            archive.writestr(item, data, compress_type=ZIP_DEFLATED)
    with ZipFile(destination) as archive:
        require(archive.namelist() == sorted(contents)
                and all(archive.read(k) == v for k, v in contents.items()), "Corrupt archive")
    return dict(sha256=file_hash(destination), entries=len(contents), bytes=destination.stat().st_size)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="A new ZIP file")
    parser.add_argument("--evidence", type=Path, help="Bundle a verified run instead of the source")
    args = parser.parse_args(argv)
    print(encode(build(args.destination, args.evidence)))


if __name__ == "__main__":
    main()
