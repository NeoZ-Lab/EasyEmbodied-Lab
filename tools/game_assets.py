"""Install the two race robots independently of the full Studio pack. Author ZZH."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys
from urllib.request import urlopen

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from paths import DATA
from tools import piano_assets

GO2_REV = "ce0169d179525c72c712df8e62475e2a0536d124"
BASE = {"go2_atomic": f"https://raw.githubusercontent.com/SafeRoboticsLab/go2_atomic_skills/{GO2_REV}/",
        "unitree_rl_gym": piano_assets.BASE}
DEPS = DATA / "playground/deps"
FILES = json.loads(Path(__file__).with_suffix(".json").read_bytes())


def check(content, name):
    size, checksum = FILES[name]
    if len(content) != size or sha256(content).hexdigest() != checksum:
        raise ValueError(f"Unexpected file {name}. Check the pinned upstream revision.")


def fetch(name, source):
    dest = DEPS / name
    if dest.exists():
        check(dest.read_bytes(), name)
        return
    package, path = name.split("/", 1)
    if source is None:
        with urlopen(BASE[package] + path, timeout=90) as response:
            data = response.read(FILES[name][0] + 1)
    else:
        data = (source / name).read_bytes()
    check(data, name)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("xb") as stream:
        stream.write(data)


def install(source=None):
    g1 = source / "unitree_rl_gym" if source else None
    piano_assets.install(piano_assets.TARGET, g1)
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda name: fetch(name, source), FILES))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["fetch", "check"])
    parser.add_argument("--from-dir", type=Path, help="Read go2_atomic/ and unitree_rl_gym/ offline")
    args = parser.parse_args()
    try:
        if args.action == "fetch":
            install(args.from_dir)
        piano_assets.verify(piano_assets.TARGET)
        for name in FILES:
            check((DEPS / name).read_bytes(), name)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"Verified {len(piano_assets.FILES) + len(FILES)} robot files. "
          f"Go2 {GO2_REV[:8]} · G1 {piano_assets.REVISION[:8]}")


if __name__ == "__main__":
    main()
