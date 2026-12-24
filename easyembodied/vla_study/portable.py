"""Package the study or stage trusted local snapshots in an empty data root. Author ZZH."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import zipfile

from .protocol import HERE, PINS, check, digest, file_hash, write

# A closed list prevents accidental distribution of run data, envs, weights or personal files.
FILES = (
    "LICENSE", "docs/CC-BY-4.0.txt", "docs/vla-study.md", "docs/vla-study.zh-CN.md",
    "easyembodied/__init__.py", "easyembodied/libero_pins.json",
    "easyembodied/tests/test_vla_study.py", "tools/vla_study.sh",
    *("easyembodied/vla_study/" + name for name in (
        "__init__.py", "__main__.py", "protocol.py", "runner.py", "audit.py", "cards.py", "portable.py",
        "requirements-cu128.txt", "viewer.css", "viewer.js", "viewer.html")),
)


def bundle(destination):
    sources = {name: (HERE.parents[1] / name).read_bytes() for name in FILES}
    with zipfile.ZipFile(destination, "x") as archive:
        for name, source in sorted(sources.items()):
            item = zipfile.ZipInfo("smolvla-study/" + name)
            item.create_system = 3
            item.external_attr = (0o100755 if name.endswith(".sh") else 0o100644) << 16
            archive.writestr(item, source, compress_type=zipfile.ZIP_DEFLATED)
    print(file_hash(destination), destination.name)


def stage(destination, model, processor, stats, assets):
    """Build just the offline input layout for this study. Never modify the supplied trees."""
    lab = destination / "lab-platform"
    check(not lab.exists(), "Provide a fresh data root")
    assets = assets.resolve(strict=True)
    tree = {p.relative_to(assets).as_posix(): file_hash(p) for p in sorted(assets.rglob("*"))
            if p.is_file() and not any(s.startswith(".") for s in p.relative_to(assets).parts)}
    check(len(tree) == PINS["assets"]["count"] and digest(tree) == PINS["assets"]["sha256"],
          "Wrong LIBERO assets")
    files = {}
    for kind, source in (("model", model), ("processor", processor), ("dataset", stats)):
        pin = PINS[kind]
        prefix = "datasets--" if kind == "dataset" else "models--"
        repo = prefix + pin["repo_id"].replace("/", "--")
        root = lab / "cache/huggingface/hub" / repo / "snapshots" / pin["revision"]
        for key, expected in pin["files"].items():
            if kind == "dataset" and key != "meta/stats.json":
                continue
            path = (source if kind == "dataset" else source / key).resolve(strict=True)
            check(file_hash(path) == expected, f"Wrong snapshot for {kind}/{key}")
            files[root / key] = path
    lab.mkdir(mode=0o700, parents=True, exist_ok=False)
    for target, path in files.items():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.symlink_to(path)
    config = lab / "config/libero/config.yaml"
    config.parent.mkdir(parents=True)
    write(config, {"assets": str(assets)})
    print(f"Verified {len(files)} snapshot files and {len(tree)} asset files")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("pack").add_argument("archive", type=Path)
    prep = commands.add_parser("stage")
    prep.add_argument("destination", type=Path)
    for name in ("model", "processor", "stats", "assets"):
        prep.add_argument("--" + name, type=Path, required=True)
    compare = commands.add_parser("compare", help="Audit and compare two separate runs without ML dependencies")
    compare.add_argument("first", type=Path)
    compare.add_argument("second", type=Path)
    compare.add_argument("--warmup-only", action="store_true", help="Compare only the 12-step Spatial warm-ups")
    args = parser.parse_args()
    if args.command == "pack":
        bundle(args.archive)
    elif args.command == "compare":
        from .audit import compare_runs
        result = compare_runs(args.first, args.second, args.warmup_only)
        print(json.dumps(result, indent=2))
        if not result["same_trace"]:
            raise SystemExit(1)
    else:
        stage(args.destination, args.model, args.processor, args.stats, args.assets)


if __name__ == "__main__":
    main()
