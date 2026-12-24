#!/usr/bin/env bash
# Native LeRobot + LIBERO, isolated from the existing ./lab and ./studio. Author ZZH.
set -euo pipefail
umask 077
: "${EMBODIED_DATA:?Set EMBODIED_DATA to an external data directory}"
if [[ $EMBODIED_DATA != /* ]]; then echo "Use an absolute EMBODIED_DATA path" >&2; exit 2; fi
repo="$(cd "$(dirname "$0")/.." && pwd)"
base="$EMBODIED_DATA/lab-platform"
venv="$base/lerobot-venv"
python="$venv/bin/python"
export UV_CACHE_DIR="$EMBODIED_DATA/cache/uv" UV_PYTHON_INSTALL_DIR="$EMBODIED_DATA/python"
export HOME="$base/home" TMPDIR="$base/tmp" XDG_CACHE_HOME="$base/cache" XDG_CONFIG_HOME="$base/config"
export HF_HOME="$base/cache/huggingface" LIBERO_CONFIG_PATH="$base/config/libero"
export HF_HUB_CACHE="$HF_HOME/hub" HF_DATASETS_CACHE="$HF_HOME/datasets" HF_LEROBOT_HOME="$HF_HOME/lerobot"
export MPLCONFIGDIR="$base/cache/mpl" NUMBA_CACHE_DIR="$base/cache/numba" TORCH_HOME="$base/cache/torch"
export TOKENIZERS_PARALLELISM=false PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 WANDB_MODE=disabled
export HF_HUB_DISABLE_TELEMETRY=1 HF_HUB_DISABLE_IMPLICIT_TOKEN=1 HF_HUB_OFFLINE=1 HF_DATASETS_OFFLINE=1
export CUDA_VISIBLE_DEVICES="" OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=4
unset HF_TOKEN HUGGING_FACE_HUB_TOKEN PYTHONPATH PYTHONHOME
mkdir -p "$HOME" "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME"
if [[ ${1:-} == setup ]]; then
    requirements="$repo/easyembodied/requirements-libero-cpu.txt"
    if [[ $# == 3 && $2 == --wheelhouse && -d $3 ]]; then
        export UV_OFFLINE=1
        if [[ ! -x $python ]]; then uv venv --python 3.12 "$venv"; fi
        # The CPU wheels have explicit upstream URLs. Keep the pinned filenames
        # and digests when resolving from a trusted local directory instead.
        local_requirements=$("$python" -B -S - "$requirements" "$3" <<'PY'
from hashlib import file_digest
from pathlib import Path
from sys import argv
from urllib.parse import unquote, urlparse

lines = []
for line in Path(argv[1]).read_text().splitlines():
    if " @ " in line:
        name, url = line.split(" @ ", 1)
        file = Path(argv[2]).resolve() / unquote(Path(urlparse(url).path).name)
        if not file.is_file():
            raise SystemExit(f"Missing CPU wheel {file.name}")
        with file.open("rb") as f:
            if urlparse(url).fragment != "sha256=" + file_digest(f, "sha256").hexdigest():
                raise SystemExit(f"Wrong local CPU wheel for {name}")
        line = name + " @ " + file.as_uri()
    lines.append(line)
print("\n".join(lines))
PY
)
        uv pip install --python "$python" --no-index --find-links "$3" --only-binary :all: -r - <<< "$local_requirements"
    elif [[ $# == 1 ]]; then
        if [[ ! -x $python ]]; then uv venv --python 3.12 "$venv"; fi
        uv pip install --python "$python" -r "$requirements"
    else
        echo "Usage: tools/research.sh setup [--wheelhouse EXISTING_DIRECTORY]" >&2
        exit 2
    fi
    exec uv pip check --python "$python"
fi
if [[ ! -x $python ]]; then echo "Run tools/research.sh setup first" >&2; exit 2; fi
# Keep the caller's working directory for relative config, asset and output arguments.
export PYTHONPATH="$repo"
if [[ ${1:-} == prepare ]]; then
    shift
    for option in "$@"; do
        if [[ $option == --fetch ]]; then export HF_HUB_OFFLINE=0; fi
    done
    exec "$python" -B -m easyembodied.resources "$@"
fi
if [[ ${1:-} == test ]]; then
    shift
    exec "$python" -B -m unittest discover -s "$repo/easyembodied/tests" "$@"
fi
if [[ ${1:-} == export ]]; then
    shift
    exec "$python" -B -m easyembodied.data export "$@"
fi
if [[ ${MUJOCO_GL:-egl} == osmesa ]]; then
    export MUJOCO_GL=osmesa PYOPENGL_PLATFORM=osmesa
else
    export MUJOCO_GL=egl PYOPENGL_PLATFORM=egl EGL_PLATFORM=surfaceless LIBGL_ALWAYS_SOFTWARE=1 LP_NUM_THREADS=4
    if [[ -f /usr/share/glvnd/egl_vendor.d/50_mesa.json ]]; then
        export __EGL_VENDOR_LIBRARY_FILENAMES=/usr/share/glvnd/egl_vendor.d/50_mesa.json
    fi
    # Device numbering changes with attached GPUs. Select the software device by capability.
    device=$("$python" -B - <<'PY'
from ctypes import CFUNCTYPE, c_char_p, c_int, c_void_p
from mujoco.egl import egl_ext as egl

address = egl.eglGetProcAddress(b"eglQueryDeviceStringEXT")
if address:
    query = CFUNCTYPE(c_char_p, c_void_p, c_int)(address)
    for index, device in enumerate(egl.eglQueryDevicesEXT()):
        if b"EGL_MESA_device_software" in (query(device, egl.EGL_EXTENSIONS) or b"").split():
            print(index)
            break
PY
)
    if [[ -z $device ]]; then echo "Install Mesa EGL software rendering or use MUJOCO_GL=osmesa" >&2; exit 2; fi
    export MUJOCO_EGL_DEVICE_ID="$device"
fi
if [[ $# == 0 || $1 == -* ]]; then set -- libero "$@"; fi
exec "$python" -B -m easyembodied "$@"
