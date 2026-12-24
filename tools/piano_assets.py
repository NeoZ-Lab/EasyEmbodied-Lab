"""Fetch or verify only the upstream G1 files required by the CPU piano. Author ZZH."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from http.client import HTTPException
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
from urllib.request import urlopen

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from paths import DATA

REVISION = "276801e46c5d433564f24658bac64f254b7d2d4b"
BASE = f"https://raw.githubusercontent.com/unitreerobotics/unitree_rl_gym/{REVISION}/"
TARGET = DATA / "playground/deps/unitree_rl_gym"
G1 = "resources/robots/g1_description/"
MESH = G1 + "meshes/"

# Byte lengths and SHA-256 of the upstream license, MJCF and all its mesh references.
FILES = {
    "LICENSE": (1561, "aef6394ba1597725a68308167324e675f562e6606027404deb1b9da254c2b9c1"),
    G1 + "g1_23dof.xml": (21281, "aaca282f79cc4cdd20fafa27656e766e35eb1455edb6f341165e27b137a036b6"),
    MESH + "pelvis.STL": (1060884, "5ba6bbc888e630550140d3c26763f10206da8c8bd30ed886b8ede41c61f57a31"),
    MESH + "pelvis_contour_link.STL": (1805184, "5cc5c2c7a312329e3feeb2b03d3fc09fc29705bd01864f6767e51be959662420"),
    MESH + "left_hip_pitch_link.STL": (181684, "4725168105ee768ee31638ef22b53f6be2d7641bfd7cfefe803488d884776fa4"),
    MESH + "left_hip_roll_link.STL": (192184, "91f25922ee8a7c3152790051bebad17b4d9cd243569c38fe340285ff93a97acf"),
    MESH + "left_hip_yaw_link.STL": (296284, "a16d88aa6ddac8083aa7ad55ed317bea44b1fa003d314fba88965b7ed0f3b55b"),
    MESH + "left_knee_link.STL": (854884, "8d92b9e3d3a636761150bb8025e32514c4602b91c7028d523ee42b3e632de477"),
    MESH + "left_ankle_pitch_link.STL": (71184, "d49e3abc6f5b12e532062cd575b87b5ef40cd2a3fc18f54a1ca5bba4f773d51d"),
    MESH + "left_ankle_roll_link.STL": (653384, "c4092af943141d4d9f74232f3cfa345afc6565f46a077793b8ae0e68b39dc33f"),
    MESH + "right_hip_pitch_link.STL": (181284, "e4f3c99d7f4a7d34eadbef9461fc66e3486cb5442db1ec50c86317d459f1a9c6"),
    MESH + "right_hip_roll_link.STL": (192684, "4c254ef66a356f492947f360dd931965477b631e3fcc841f91ccc46d945d54f6"),
    MESH + "right_hip_yaw_link.STL": (296284, "e479c2936ca2057e9eb2f7dff6c189b7419d7b8484dea0b298cbb36a2a6aa668"),
    MESH + "right_knee_link.STL": (852284, "63c4008449c9bbe701a6e2b557b7a252e90cf3a5abcf54cee46862b9a69f8ec8"),
    MESH + "right_ankle_pitch_link.STL": (71184, "15be426539ec1be70246d4d82a168806db64a41301af8b35c197a33348c787a9"),
    MESH + "right_ankle_roll_link.STL": (653784, "4b66222ea56653e627711b56d0a8949b4920da5df091da0ceb343f54e884e3a5"),
    MESH + "waist_yaw_link.STL": (336284, "2883f20e03f09b669b5b4ce10677ee6b5191c0934b584d7cbaef2d0662856ffb"),
    MESH + "torso_link.STL": (2232984, "e96d023f0368a4e3450b86ca5d4f10227d8141156a373e7da8cb3c93266523e0"),
    MESH + "logo_link.STL": (243384, "8571a0a19bc4916fa55f91449f51d5fdefd751000054865a842449429d5f155b"),
    MESH + "head_link.STL": (932784, "005fb67fbd3eff94aa8bf4a6e83238174e9f91b6721f7111594322f223724411"),
    MESH + "waist_support_link.STL": (150484, "1fae9e1bb609848a1667d32eed8d6083ae443538a306843056a2a660f1b2926a"),
    MESH + "left_shoulder_pitch_link.STL": (176784, "f0d1cfd02fcf0d42f95e678eeca33da3afbcc366ffba5c052847773ec4f31d52"),
    MESH + "left_shoulder_roll_link.STL": (400284, "fb9df21687773522598dc384f1a2945c7519f11cbc8bd372a49170316d6eee88"),
    MESH + "left_shoulder_yaw_link.STL": (249184, "1aa97e9748e924336567992181f78c7cd0652fd52a4afcca3df6b2ef6f9e712e"),
    MESH + "left_elbow_link.STL": (88784, "fa752198accd104d5c4c3a01382e45165b944fbbc5acce085059223324e5bed3"),
    MESH + "left_wrist_roll_rubber_hand.STL": (3484884, "e81030abd023bd9e4a308ef376d814a2c12d684d8a7670c335bbd5cd7809c909"),
    MESH + "right_shoulder_pitch_link.STL": (176784, "24cdb387e0128dfe602770a81c56cdce3a0181d34d039a11d1aaf8819b7b8c02"),
    MESH + "right_shoulder_roll_link.STL": (401884, "962b97c48f9ce9e8399f45dd9522e0865d19aa9fd299406b2d475a8fc4a53e81"),
    MESH + "right_shoulder_yaw_link.STL": (249984, "a0b76489271da0c72461a344c9ffb0f0c6e64f019ea5014c1624886c442a2fe5"),
    MESH + "right_elbow_link.STL": (88784, "1be925d7aa268bb8fddf5362b9173066890c7d32092c05638608126e59d1e2ab"),
    MESH + "right_wrist_roll_rubber_hand.STL": (3481584, "0729aff1ac4356f9314de13a46906267642e58bc47f0d8a7f17f6590a6242ccf"),
}


def _read(stream, name):
    size, checksum = FILES[name]
    data = stream.read(size + 1)
    if len(data) < size:
        raise OSError(f"Incomplete G1 file {name}")
    if len(data) != size or sha256(data).hexdigest() != checksum:
        raise ValueError(f"Unexpected G1 file {name}. Check revision {REVISION}")
    return data


def _local(root, name):
    with (root / name).open("rb") as f:
        return _read(f, name)


def verify(root):
    for name in FILES:
        _local(root, name)


def _download(name):
    for attempt in range(4):
        try:
            with urlopen(BASE + name, timeout=90) as response:
                if not response.geturl().startswith("https://"):
                    raise ValueError("Insecure G1 asset redirect")
                return _read(response, name)
        except (OSError, HTTPException) as error:
            if attempt == 3:
                raise OSError(f"Cannot download {name} ({error}). Try fetch --from-dir") from error
            time.sleep(2 ** attempt)


def install(root, source=None):
    """Existing checkouts are read-only, including incomplete installations."""
    if os.path.lexists(root):
        verify(root)
        return
    root.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".piano-", dir=root.parent) as tmp:
        stage = Path(tmp) / "unitree_rl_gym"

        def copy(name):
            data = _local(source, name) if source is not None else _download(name)
            dest = stage / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)

        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(copy, FILES))
        verify(stage)
        if os.path.lexists(root):
            verify(root)
        else:
            stage.rename(root)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("fetch", "check"))
    p.add_argument("--from-dir", type=Path, help="Read an existing Unitree RL Gym checkout offline")
    args = p.parse_args()
    if args.action == "check" and args.from_dir is not None:
        p.error("Use --from-dir with fetch")
    try:
        if args.action == "fetch":
            install(TARGET, args.from_dir)
        else:
            verify(TARGET)
    except (OSError, ValueError) as error:
        p.error(f"{error}. Existing files are preserved. Check EMBODIED_DATA")
    print(f"Verified {len(FILES)} G1 files in {TARGET}\nUnitree RL Gym {REVISION}")


if __name__ == "__main__":
    main()
