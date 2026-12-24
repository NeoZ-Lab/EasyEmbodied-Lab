#!/usr/bin/env bash
# An offline, one-GPU SmolVLA study. Author ZZH.
set -euo pipefail
umask 077
: "${EMBODIED_DATA:?Set EMBODIED_DATA to the data volume used with tools/research.sh}"
repo=$(cd "$(dirname "$0")/.." && pwd)
lab="$EMBODIED_DATA/lab-platform"
base="${VLA_HOME:-$lab/phase4/vla}"
[[ $base == /* && $lab == /* ]] || { echo 'Use absolute data paths' >&2; exit 2; }
export HOME="$base/home" TMPDIR="$base/tmp" XDG_CACHE_HOME="$base/cache" XDG_CONFIG_HOME="$base/config"
export LIBERO_CONFIG_PATH="$base/config/libero" HF_HOME="$base/cache/huggingface"
export HF_HUB_CACHE="$HF_HOME/hub" HF_LEROBOT_HOME="$HF_HOME/lerobot" HF_DATASETS_CACHE="$HF_HOME/datasets"
export HF_HUB_OFFLINE=1 HF_DATASETS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 HF_HUB_DISABLE_IMPLICIT_TOKEN=1
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 TOKENIZERS_PARALLELISM=false WANDB_MODE=disabled
export CUDA_CACHE_PATH="$base/cache/cuda" TORCH_HOME="$base/cache/torch" NUMBA_CACHE_DIR="$base/cache/numba"
export MPLCONFIGDIR="$base/cache/mpl" TRITON_CACHE_DIR="$base/cache/triton" TORCHINDUCTOR_CACHE_DIR="$base/cache/inductor"
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 CUBLAS_WORKSPACE_CONFIG=:4096:8
unset HF_TOKEN HUGGING_FACE_HUB_TOKEN PYTHONPATH PYTHONHOME
mkdir -p "$HOME" "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME"
python="$base/runtime/bin/python"
if [[ ${1:-} == setup && $# == 2 ]]; then
    # Never install into the source environments. Point a fresh venv at two trusted local trees.
    export CUDA_VISIBLE_DEVICES=""
    [[ ! -e "$base/runtime" ]] || { echo "Choose a fresh VLA_HOME" >&2; exit 2; }
    "$lab/lerobot-venv/bin/python" -I -B -m venv --without-pip "$base/runtime"
    "$python" -I -B - "$lab/lerobot-venv" "$2" <<'PY'
from pathlib import Path
import shutil
import sys
if sys.version_info[:2] != (3, 12):
    raise SystemExit("Expected CPython 3.12")
dest = Path(sys.prefix) / "lib/python3.12/site-packages"
cpu, cuda = [Path(s).resolve(strict=True) / "lib/python3.12/site-packages" for s in sys.argv[1:]]
if not (cpu / "lerobot").is_dir() or not (cuda / "torch").is_dir():
    raise SystemExit("Expected trusted LeRobot and CUDA environments for Python 3.12")
for source in (cpu, cuda):
    for entry in source.iterdir():
        name = entry.name
        if name.startswith((".", "_virtualenv", "__pycache__", "torchcodec")):
            continue
        if name.startswith(("torch", "functorch", "triton", "nvidia")) != (source == cuda):
            continue
        if name.endswith(".dist-info"):
            shutil.copytree(entry, dest / name)
        else:
            (dest / name).symlink_to(entry)
PY
    exit
fi
if [[ ${1:-} != run && ${1:-} != smoke ]] || [[ $# != 2 ]]; then
    echo 'Usage: tools/vla_study.sh setup CUDA_VENV | run NEW_DIR | smoke NEW_DIR' >&2
    exit 2
fi
[[ -x $python ]] || { echo "Run tools/vla_study.sh setup first" >&2; exit 2; }
: "${CUDA_VISIBLE_DEVICES:?Choose exactly one GPU by its NVIDIA GPU-UUID}"
[[ $CUDA_VISIBLE_DEVICES =~ ^GPU-[[:xdigit:]-]{36}$ ]] || { echo "Provide one GPU UUID" >&2; exit 2; }
free=$(nvidia-smi --id="$CUDA_VISIBLE_DEVICES" --query-gpu=memory.free --format=csv,noheader,nounits)
[[ $free =~ ^[0-9]+$ && $free -ge 12288 ]] || { echo 'Need at least 12 GiB free' >&2; exit 2; }
echo "Free before launch: $free MiB"
# Force Mesa software rendering. CUDA inference uses the selected GPU only.
export MUJOCO_GL=egl PYOPENGL_PLATFORM=egl EGL_PLATFORM=surfaceless LIBGL_ALWAYS_SOFTWARE=1 LP_NUM_THREADS=4
export __EGL_VENDOR_LIBRARY_FILENAMES=/usr/share/glvnd/egl_vendor.d/50_mesa.json
export TQDM_DISABLE=1
device=$("$python" -I -B - <<'PY'
from ctypes import CFUNCTYPE, c_char_p, c_int, c_void_p
from mujoco.egl import egl_ext as egl
query = CFUNCTYPE(c_char_p, c_void_p, c_int)(egl.eglGetProcAddress(b"eglQueryDeviceStringEXT"))
for i, dev in enumerate(egl.eglQueryDevicesEXT()):
    if b"EGL_MESA_device_software" in (query(dev, egl.EGL_EXTENSIONS) or b"").split():
        print(i)
        break
PY
)
[[ -n $device ]] || { echo 'Need Mesa software EGL' >&2; exit 2; }
unset MUJOCO_EGL_DEVICE_ID
export VLA_MESA_DEVICE_ID="$device"
export PYTHONPATH="$repo"
exec "$python" -P -u -B -m easyembodied.vla_study "$1" "$2" --lab "$lab"
