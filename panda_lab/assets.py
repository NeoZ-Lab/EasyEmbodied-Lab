"""Explicit, verified installation of the upstream Panda files outside this package."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from http.client import HTTPException
import json
import os
from pathlib import Path
import re
import tempfile
import time
from urllib.request import urlopen

DATA = Path(__file__).resolve().parent / "data"
REVISION = "fb36886b3023db08c198264e1e9956ab202c3e3b"
BASE = ("https://raw.githubusercontent.com/google-deepmind/mujoco_menagerie/"
        f"{REVISION}/franka_emika_panda/")


def directory():
    root = os.environ.get("EMBODIED_DATA")
    if root:
        base = Path(root).expanduser()
    else:
        cache = os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"
        base = Path(cache).expanduser() / "easyembodied-lab"
    return base.resolve() / "playground/deps/menagerie/panda"


def manifest():
    files = json.loads((DATA / "menagerie.json").read_text(encoding="utf-8"))
    if len(files) != 69 or not {"panda.xml", "LICENSE"} <= files.keys():
        raise ValueError("Incomplete Panda manifest")
    for name in files:
        if name not in ("panda.xml", "LICENSE") and not re.fullmatch(
                r"assets/[A-Za-z0-9_-]+\.(obj|stl)", name):
            raise ValueError(f"Unexpected Panda asset name {name!r}")
    return files


def check(name, content, expected):
    if len(content) != expected["bytes"] or sha256(content).hexdigest() != expected["sha256"]:
        raise ValueError(f"Panda file differs from the pinned revision, {name}")


def read_local(root, name, expected):
    path = root / name
    if not path.is_file():
        raise FileNotFoundError(f"Missing Panda file {path}")
    with path.open("rb") as handle:
        content = handle.read(expected["bytes"] + 1)
    check(name, content, expected)
    return content


def verify(root):
    for name, expected in manifest().items():
        read_local(root, name, expected)


def download(name, expected):
    for attempt in range(3):
        try:
            with urlopen(BASE + name, timeout=60) as response:
                if not response.geturl().startswith("https://"):
                    raise ValueError("Insecure redirect while fetching Panda files")
                content = response.read(expected["bytes"] + 1)
            check(name, content, expected)
            return content
        except (OSError, HTTPException, ValueError) as exc:
            if attempt == 2:
                raise OSError(f"Cannot fetch {name} from {BASE} ({exc})") from exc
            time.sleep(2 ** attempt)


def install(source=None):
    """Publish a complete verified directory atomically. Never replace an existing installation."""
    target = directory()
    if target.exists():
        verify(target)
        return target
    files = manifest()
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".panda-", dir=target.parent) as tmp:
        stage = Path(tmp) / "panda"
        (stage / "assets").mkdir(parents=True)

        def copy(name):
            entry = files[name]
            content = (read_local(source, name, entry) if source is not None
                       else download(name, entry))
            (stage / name).write_bytes(content)

        # A failed request or a wrong local revision leaves the destination untouched.
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(copy, files))
        verify(stage)
        stage.rename(target)
    return target
