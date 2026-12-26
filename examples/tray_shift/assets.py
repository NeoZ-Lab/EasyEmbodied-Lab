"""Obtain the official Seeed model only on request. All files stay in the asset cache."""

import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

from panda_lab import assets as panda

REVISION = "d36bda5c5afeb87d420a72cbc38ee9ac15d27465"
BASE = (
    f"https://raw.githubusercontent.com/Seeed-Projects/reBot-DevArm/{REVISION}/Rebot_Arm_description/DM/"
)
XML = "mjcf/rebotarm_b601_colored.xml"
LICENSE = "mjcf/SOURCE_LICENSE.txt"


def directory():
    return panda.directory().parents[1] / "seeed" / "b601-dm"


def manifest():
    records = json.loads(Path(__file__).with_name("b601.json").read_text(encoding="utf-8"))
    if len(records) != 43 or not {XML, LICENSE} <= records.keys():
        raise ValueError("Incomplete B601-DM file list")
    for name in records:
        if name not in (XML, LICENSE) and not re.fullmatch(
            r"meshes/(?:visual|collision|shared|mujoco_collision)/[A-Za-z0-9_-]+\.stl", name
        ):
            raise ValueError(f"Unexpected B601-DM asset name {name!r}")
    return records


def read_local(root, name, expected):
    try:
        return panda.read_local(root, name, expected)
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"Missing B601-DM file {root / name}") from exc
    except ValueError as exc:
        raise ValueError(f"B601-DM file differs from the pinned revision, {name}") from exc


def verify(root):
    for name, expected in manifest().items():
        read_local(root, name, expected)


def download(name, expected):
    for attempt in range(3):
        try:
            with urlopen(BASE + name, timeout=60) as response:
                if not response.geturl().startswith("https://"):
                    raise ValueError("Insecure asset redirect")
                data = response.read(expected["bytes"] + 1)
            if len(data) != expected["bytes"]:
                raise ValueError(f"Incomplete B601-DM asset {name}")
            return data
        except (OSError, HTTPException, ValueError) as exc:
            if attempt == 2:
                raise OSError(f"Cannot fetch {name} from {BASE} ({exc})") from exc
            time.sleep(2**attempt)


def install(source=None):
    dest = directory()
    if dest.exists():
        verify(dest)
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".b601-", dir=dest.parent) as tmp:
        stage = Path(tmp) / "b601-dm"
        files = manifest()
        for name in files:
            (stage / name).parent.mkdir(exist_ok=True, parents=True)

        def copy(name):
            entry = files[name]
            data = read_local(source, name, entry) if source is not None else download(name, entry)
            (stage / name).write_bytes(data)

        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(copy, files))
        verify(stage)
        stage.rename(dest)
    return dest
