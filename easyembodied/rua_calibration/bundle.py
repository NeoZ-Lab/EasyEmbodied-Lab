"""Package the experiment and both disjoint panels for offline review. Author ZZH."""
from __future__ import annotations

import argparse
from hashlib import sha256
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from ..config import require
from ..records import encode
from ..rua_study.bundle import EVIDENCE, SOURCE
from ..rua_study.study import file_hash
from .audit import audit
from .report import OUTPUT, RAW, report

FILES = (*SOURCE, "docs/rua-calibration.md", "docs/rua-calibration.zh-CN.md",
         "easyembodied/tests/test_rua_calibration.py",
         *("easyembodied/rua_calibration/" + f for f in ("__init__.py", "__main__.py", "audit.py",
            "bundle.py", "cards.py", "engine.py", "plan.py", "report.py")))

INTRO = """# Panda · Fast-RUA calibration

Author ZZH · [English](docs/rua-calibration.md) · [简体中文](docs/rua-calibration.zh-CN.md)

This independent EasyEmbodied Lab subset includes the original input ablation and the threshold study.
The first command below needs only the source. To check recorded results, extract the matching evidence
ZIP into the same directory. New runs need separate third-party model and robot files.

这个独立的 EasyEmbodied Lab 子集包含输入消融和后续阈值校准。第一条命令只需源码。
核对记录时，将配套凭据 ZIP 解压到同一目录。重新运行需另备第三方模型与机器人文件。

```bash
python3 -B -S -m unittest easyembodied.tests.test_rua_local easyembodied.tests.test_rua_study easyembodied.tests.test_rua_calibration
python3 -B -S -m easyembodied.rua_calibration verify --out run --dev dev
```
"""


def build(destination, evidence=None, dev=None):
    require((dev is None) == (evidence is None), "Provide both test and development directories")
    if evidence:
        report(evidence, verify=True)
        audit(evidence, dev, False, None)
        items = {"dev/" + p: (dev / p).read_bytes() for p in EVIDENCE}
        items.update({"run/" + p: (evidence / p).read_bytes() for p in (*RAW, *OUTPUT, "hashes.json")})
        label = "evidence-files.json"
    else:
        root = Path(__file__).resolve().parents[2]
        items = {p: (root / p).read_bytes() for p in FILES}
        items["README.md"] = INTRO.encode()
        label = "source-files.json"
    hashes = {name: sha256(data).hexdigest() for name, data in items.items()}
    items[label] = (encode(dict(author="ZZH", sha256=hashes)) + "\n").encode()
    with ZipFile(destination, "x") as archive:
        for name, data in sorted(items.items()):
            entry = ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, data, compress_type=ZIP_DEFLATED)
    with ZipFile(destination) as archive:
        require(archive.namelist() == sorted(items) and all(archive.read(p) == d for p, d in items.items()),
                "Archive does not match inputs")
    return dict(sha256=file_hash(destination), entries=len(items), bytes=destination.stat().st_size)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--evidence", type=Path, help="Complete test run")
    parser.add_argument("--dev", type=Path, help="Complete development study")
    args = parser.parse_args(argv)
    print(encode(build(args.destination, args.evidence, args.dev)))


if __name__ == "__main__":
    main()
