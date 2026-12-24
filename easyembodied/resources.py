"""Pin only the upstream files used in the CPU research example. Author ZZH."""
from __future__ import annotations

import argparse
from hashlib import sha256
from importlib.util import find_spec
import json
import os
from pathlib import Path

from .config import require
from .records import digest

PINS = json.loads(Path(__file__).with_name("libero_pins.json").read_text(encoding="utf-8"))


def _sha(path):
    h = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _verify_assets(root):
    require(root.is_dir(), "Provide --assets PATH to a LIBERO assets tree or prepare --fetch")
    files = {p.relative_to(root).as_posix(): _sha(p) for p in sorted(root.rglob("*"))
             if p.is_file() and not any(s.startswith(".") for s in p.relative_to(root).parts)}
    require(len(files) == PINS["assets"]["count"] and digest(files) == PINS["assets"]["sha256"],
            "LIBERO assets differ from the selected revision. Use an unmodified tree")


def verify_installation():
    """Also verify the effective asset and task locations on subsequent offline runs."""
    folder = Path(os.environ["LIBERO_CONFIG_PATH"])
    config = json.loads((folder / "config.yaml").read_text())
    base = Path(find_spec("libero").submodule_search_locations[0]) / "libero"
    require(Path(config["bddl_files"]) == base / "bddl_files" and
            Path(config["init_states"]) == base / "init_files", "Wrong LIBERO task or reset directory")
    assets = Path(config["assets"])
    require((Path.home() / ".cache/libero/assets").resolve() == assets.resolve(),
            "LIBERO asset location differs from the prepared installation")
    _verify_assets(assets)


def _configure(assets):
    # hf-libero also consults ~/.cache/libero/assets even with LIBERO_CONFIG_PATH set.
    # The launcher supplies an isolated HOME on the data volume. Don't touch a personal HOME.
    folder = Path(os.environ["LIBERO_CONFIG_PATH"])
    target = Path.home() / ".cache" / "libero" / "assets"
    require(Path.home().resolve() == folder.parents[1].resolve() / "home",
            "Run tools/research.sh prepare with its isolated home")
    assets = assets.resolve(strict=True)
    _verify_assets(assets)
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        target.symlink_to(assets, target_is_directory=True)
    require(target.resolve() == assets, "Different asset tree already installed")
    base = Path(find_spec("libero").submodule_search_locations[0]) / "libero"
    config = dict(benchmark_root=base, bddl_files=base / "bddl_files",
                  init_states=base / "init_files", datasets=folder.parents[1] / "datasets",
                  assets=assets)
    path = folder / "config.yaml"
    folder.mkdir(exist_ok=True, parents=True)
    expected = json.loads(json.dumps(config, default=str))
    if path.exists():
        require(json.loads(path.read_text()) == expected, "Existing LIBERO config differs, use a new root")
    else:
        with path.open("x") as f:
            json.dump(expected, f, indent=2)


def snapshots(fetch=False):
    """Verify the local cache. Never use a floating revision or executable Hub code."""
    from huggingface_hub import hf_hub_download

    paths = {}
    for key in ("dataset", "processor", "model"):
        pin = PINS[key]
        for name, expected in pin["files"].items():
            file = Path(hf_hub_download(pin["repo_id"], filename=name, revision=pin["revision"],
                                        repo_type="dataset" if key == "dataset" else "model",
                                        token=False, local_files_only=not fetch))
            require(_sha(file) == expected, f"Checksum mismatch in {key}/{name}")
            root = file.parents[len(Path(name).parts) - 1]
            require(paths.setdefault(key, root) == root, "Mixed snapshots")
    return paths


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="Allow fetching pinned public files")
    parser.add_argument("--assets", type=Path, help="Reuse a local copy of the verified asset tree")
    args = parser.parse_args()
    root = args.assets or Path.home() / ".cache" / "libero" / "assets"
    if not args.assets and not root.exists() and args.fetch:
        from huggingface_hub import snapshot_download
        pin = PINS["assets"]
        root = Path(snapshot_download(pin["repo_id"], revision=pin["revision"],
                                      repo_type="dataset", token=False, max_workers=3))
    _configure(root)
    snapshots(args.fetch)
    for key, pin in PINS.items():
        print("Verified", key, pin["repo_id"], pin["revision"])


if __name__ == "__main__":
    main()
