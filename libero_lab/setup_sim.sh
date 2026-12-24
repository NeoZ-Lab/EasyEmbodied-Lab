#!/usr/bin/env bash
# Set up LIBERO under EMBODIED_DATA without modifying global Python or ~/.libero.
set -euo pipefail
umask 077
code=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
D=${EMBODIED_DATA:-$code/../data}
mkdir -p "$D"
D=$(cd "$D" && pwd -P)
export EMBODIED_DATA="$D" UV_CACHE_DIR="$D/cache/uv" UV_PYTHON_INSTALL_DIR="$D/python"
export XDG_CACHE_HOME="$D/cache" TMPDIR="$D/tmp" PYTHONDONTWRITEBYTECODE=1
mkdir -p "$D"/{cache/uv,cache/sim,config/libero,datasets,deps,tmp,python}
V="$D/sim-venv"
if [[ ! -x "$V/bin/python" ]]; then
    uv python install --no-bin 3.10.22
    uv venv --managed-python --python 3.10.22 "$V"
fi
uv pip install --python "$V/bin/python" -r "$code/requirements-sim.txt"
uv pip check --python "$V/bin/python"

rev=8f1084e3132a39270c3a13ebe37270a43ece2a01
digest=05ffcf8349b2e7ef31b038451253d76ca757debbf88c3a0c1de569ca38a80b14
archive="$D/cache/sim/libero-$rev.tar.gz"
source_dir="$D/deps/LIBERO"
if [[ ! -e "$source_dir" ]]; then
    if [[ ! -e "$archive" ]]; then
        curl --fail --location --retry 4 --retry-all-errors --connect-timeout 30 \
            "https://codeload.github.com/Lifelong-Robot-Learning/LIBERO/tar.gz/$rev" \
            --output "$archive.part"
        echo "$digest  $archive.part" | sha256sum -c -
        mv "$archive.part" "$archive"
    fi
    echo "$digest  $archive" | sha256sum -c -
    work=$(mktemp -d "$TMPDIR/libero-XXXXXXXX")
    tar --strip-components=1 -xzf "$archive" -C "$work"
    echo "$rev" > "$work/.revision"
    mv -T "$work" "$source_dir"
fi
if [[ ! -f "$source_dir/.revision" || $(cat "$source_dir/.revision") != "$rev" ]]; then
    echo "Unexpected existing LIBERO tree in $source_dir. Use a separate EMBODIED_DATA." >&2
    exit 1
fi

# Each pinned pruned_init archive contains a NumPy ndarray and no torch tensors.
# Convert once, using a restricted reader, then use allow_pickle=False at runtime.
"$V/bin/python" -B - <<'PY'
import codecs
import os
from pathlib import Path
import pickle
import runpy
import zipfile

import numpy as np
import yaml

data = Path(os.environ["EMBODIED_DATA"])
base = data / "deps/LIBERO/libero/libero"
cfg = {"benchmark_root": base, "bddl_files": base / "bddl_files", "init_states": base / "init_files",
       "datasets": data / "datasets", "assets": base / "assets"}
if not all(path.is_dir() for path in cfg.values()):
    raise RuntimeError("Missing LIBERO data. Inspect the pinned source tree.")
config = data / "config/libero/config.yaml"
config.with_suffix(".part").write_text(yaml.safe_dump({k: str(v) for k, v in cfg.items()}))
config.with_suffix(".part").replace(config)


class ArrayReader(pickle.Unpickler):
    allowed = {
        ("numpy.core.multiarray", "_reconstruct"): np.core.multiarray._reconstruct,
        ("numpy", "ndarray"): np.ndarray,
        ("numpy", "dtype"): np.dtype,
        ("_codecs", "encode"): codecs.encode,
    }

    def find_class(self, module, name):
        return self.allowed[(module, name)]


tasks = runpy.run_path(str(base / "benchmark/libero_suite_task_map.py"))["libero_task_map"]["libero_spatial"]
for idx, stem in enumerate(tasks):
    with zipfile.ZipFile(cfg["init_states"] / "libero_spatial" / f"{stem}.pruned_init") as archive:
        arr = ArrayReader(archive.open("archive/data.pkl")).load()
    if arr.shape != (50, 92) or not np.isfinite(arr).all():
        raise ValueError(f"Unexpected data for {stem}")
    path = data / "datasets" / f"libero_spatial_t{idx}.npy"
    with path.with_suffix(".part").open("wb") as output:
        np.save(output, arr, allow_pickle=False)
    path.with_suffix(".part").replace(path)
print(f"LIBERO Spatial ready with {len(tasks)} tasks × 50 initial states under {data}")
PY
