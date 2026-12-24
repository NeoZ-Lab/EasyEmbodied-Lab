"""Prepare selected, already verified study archives for local use. Author ZZH."""
from __future__ import annotations

import argparse
from hashlib import sha256
from pathlib import Path, PurePosixPath
import stat
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from ..config import require
from ..records import encode
from .lessons import LABS
from .packages import Downloads

REPO = Path(__file__).resolve().parents[2]
FOLDERS = {key: folder for key, folder, _, _ in LABS}
# Native exporters differ in their filenames and directory layout. Preserve their inner manifests.
SOURCES = {
    "jepa": ("jepa-study", "python -B -m easyembodied.jepa_study --out ../measurements verify"),
    "forecast": ("jepa-forecast", "python -B -m easyembodied.jepa_forecast verify "
                 "--out ../measurements/forecast --reference ../measurements/reference"),
    "rua_lab": ("rua-study", "python -B -S -m easyembodied.rua_study verify --out run"),
    "rua_cal": ("rua-calibration", "python -B -S -m easyembodied.rua_calibration verify --out run --dev dev"),
    "pi": ("pi-study", 'EMBODIED_DATA="$PWD/../measurements/raw" python -B -m easyembodied.pi_study.report offline'),
    "piano_rl": ("piano-rl", "python -B -m easyembodied.piano_rl verify --base base --out study --workers 4"),
    **{name: ("", "python -B -S evidence/check.py\n"
               f"python -B -S -m easyembodied.{module} audit evidence/panel --reports rebuilt\n"
               "python -B -S evidence/check.py --reports")
       for name, module in (("vla", "vla_study"), ("vla_inputs", "vla_inputs"))},
}
NOTICE = """EasyEmbodied Lab · Author ZZH · Local research copy

Original code is MIT. Original teaching material and illustrations are CC BY 4.0.
Upstream models, robot assets, datasets and service outputs retain their own terms.
No further rights to redistribute observations, weights or model outputs are granted here.
Review each upstream license before sharing data.

EasyEmbodied Lab · 作者 ZZH · 本地研究副本

原创代码采用 MIT，原创教材与图例采用 CC BY 4.0。上游模型、机器人资产、
数据集及服务输出各有其条款。本包不额外授予观测实录、权重或模型输出的再分发权。
共享数据前请逐项核对上游许可。
"""


def start(key, directory, command):
    sub = {"vla": "smolvla-study", "vla_inputs": "smolvla-inputs"}.get(key, "code")
    return f"""# EasyEmbodied Lab · {key}

**Author ZZH** · Simulation only

Extract the source and matching evidence into one new folder. Open `{directory}/OPEN.html`
to explore recorded measurements. For the numerical check, start a shell in `{directory}`.
Use Python 3.12 and Bash. Commands with `-S` need only the standard library. For the other
checks install NumPy 2.2.6. Each native guide covers fresh runs and additional dependencies.

**作者 ZZH** · 仅限仿真

将配对源码和实测证据解压到同一新目录。打开 `{directory}/OPEN.html` 查看已有记录。
在 `{directory}` 内用 Python 3.12 和 Bash 复算。带 `-S` 的命令只需要标准库，其余
数值检查需安装 NumPy 2.2.6。重新训练和仿真所需的依赖见各实验内的指南。

```bash
cd {sub}
{command}
```

These commands reuse saved measurements. Keep a clean copy of the evidence.
以上命令复用既有记录。请保留未经修改的原始证据。
""".encode("utf-8")


def read_archive(path, prefix, seen):
    """Copy regular entries only. Never extract or execute files supplied by an archive."""
    require(path.is_file() and not path.is_symlink(), f"Missing regular study archive {path.name}")
    contents = {}
    with ZipFile(path) as src:
        entries = src.infolist()
        require(0 < len(entries) <= 5000 and sum(i.file_size for i in entries) <= 256 * 1024**2,
                "Unexpected study archive size")
        for info in entries:
            name = info.filename
            parts = PurePosixPath(name)
            require(not info.is_dir() and not parts.is_absolute() and parts.parts and
                    ".." not in parts.parts and name == parts.as_posix() and
                    not any(c in name for c in "\\:") and name.isprintable() and
                    stat.S_IFMT(info.external_attr >> 16) in (0, stat.S_IFREG), "Unsafe entry")
            require(parts.suffix.lower() in {".py", ".js", ".html", ".css", ".json", ".jsonl", ".md", ".txt",
                                             ".sh", ".npz", ".sha256", ".png", ".gz"} or parts.name == "LICENSE",
                    "Unexpected file type")
            full = prefix + name
            require(full.casefold() not in seen, "Duplicate study entry")
            seen.add(full.casefold())
            contents[full] = src.read(info)
    return contents


def recorded_view(root, key, out):
    """Write a data-only workbench page with just one set of cards and its pinned lesson."""
    from .__main__ import export
    from .evidence import independent
    from .lab import Lab

    study = independent(root, [key])
    with TemporaryDirectory(dir=out) as tmp:
        tmp = Path(tmp)
        path = tmp / "study.json"
        path.write_text(encode(study) + "\n", encoding="utf-8")
        for k, folder, page, public in LABS:
            if k == key and page and folder + "/" + page in study["sources"]:
                (tmp / public).write_bytes((root / folder / page).read_bytes())
        export(Lab(study=path), tmp / "OPEN.html")
        return {p.name: p.read_bytes() for p in tmp.iterdir()}


def pack(root, key, out, evidence):
    folder = FOLDERS[key]
    stem, command = SOURCES[key]
    directory = "EasyEmbodied-" + (stem or folder)
    files = {}
    seen = set()
    for part in (("source", "evidence") if evidence else ("source",)):
        name = f"{key}-{part}.zip"
        original = root / folder / ((stem + "-" if stem else "") + part + ".zip")
        prefix = "measurements/" if part == "evidence" and key in ("jepa", "forecast", "pi") else "code/"
        contents = read_archive(original, prefix if stem else "", seen)
        if part == "source":
            extra = {"MIT.txt": (REPO / "LICENSE").read_bytes(),
                     "CC-BY-4.0.txt": (REPO / "docs/CC-BY-4.0.txt").read_bytes(),
                     "USE.txt": NOTICE.encode(), "START.md": start(key, directory, command)}
        else:
            extra = {"DATA-USE.txt": NOTICE.encode(), **recorded_view(root, key, out)}
        manifest = part + "-SHA256SUMS.txt"
        for key_name in (*extra, manifest):
            require(key_name.casefold() not in seen, "Duplicate guide or lesson")
            seen.add(key_name.casefold())
        contents.update(extra)
        contents[manifest] = "".join(sha256(body).hexdigest() + "  " + path + "\n"
                                     for path, body in sorted(contents.items())).encode()
        with ZipFile(out / name, "x") as dst:
            for rel, body in sorted(contents.items()):
                info = ZipInfo(directory + "/" + rel)
                info.external_attr = (stat.S_IFREG | (0o755 if rel.endswith(".sh") else 0o644)) << 16
                dst.writestr(info, body, compress_type=ZIP_DEFLATED)
        files[name] = sha256((out / name).read_bytes()).hexdigest()
    return files


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True, help="Root of trusted, verified native study exports")
    parser.add_argument("--only", nargs="+", choices=list(SOURCES), required=True, help="Include only these studies")
    parser.add_argument("--out", type=Path, required=True, help="A new directory")
    parser.add_argument("--with-evidence", action="store_true", help="Include separate evidence ZIPs for local use")
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=False)
    manifest = {}
    for key in dict.fromkeys(args.only):
        manifest.update(pack(args.root, key, args.out, args.with_evidence))
    (args.out / "packages.json").write_text(encode(manifest) + "\n", encoding="utf-8")
    result = Downloads(args.out)
    for name, entry in sorted(result.index.items()):
        print(entry["sha256"], name)


if __name__ == "__main__":
    main()
