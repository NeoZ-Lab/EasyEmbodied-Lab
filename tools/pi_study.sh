#!/usr/bin/env bash
# Two OpenPI releases, identical native LIBERO conditions. Author ZZH.
set -euo pipefail
umask 077
if [[ $# != 2 || $2 != /* || ! $1 =~ ^(run|report|verify|replay)$ ]]; then
    echo 'Usage: tools/pi_study.sh run NEW_ABSOLUTE_DIR | report|verify|replay ABSOLUTE_DIR' >&2
    exit 2
fi
: "${EMBODIED_DATA:?Set EMBODIED_DATA to the existing LIBERO and OpenPI installation}"
source_data=$(cd "$EMBODIED_DATA" && pwd -P)
out="$2"
cd "$(dirname "$0")/.."
base="$out/raw"
if [[ $1 == run ]]; then
    : "${CUDA_VISIBLE_DEVICES:?Choose one GPU by physical UUID}"
    [[ $CUDA_VISIBLE_DEVICES =~ ^GPU-[[:xdigit:]-]{36}$ ]] || { echo 'Choose one GPU UUID' >&2; exit 2; }
    [[ ! -e $out && ! -L $out ]] || { echo 'Use a fresh output path' >&2; exit 2; }
    mkdir -p "$base"/{deps,models,config/libero,cache,tmp}
    for name in inference-venv sim-venv deps/LIBERO deps/openpi-jepawam datasets models/pi05 models/pi05-jepa models/paligemma_tokenizer.model config/libero/config.yaml; do
        test -e "$source_data/$name"
        ln -s "$source_data/$name" "$base/$name"
    done
    export PI_STUDY_GPU="$CUDA_VISIBLE_DEVICES"
fi
export EMBODIED_DATA="$base" EMBODIED_RENDERER=cpu EMBODIED_FAST_PREVIEW=0 EMBODIED_MEMORY_PROFILE=a800-batch1
export CUDA_VISIBLE_DEVICES='' PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1
export TMPDIR="$base/tmp" XDG_CACHE_HOME="$base/cache" XDG_CONFIG_HOME="$base/config"
export HF_HOME="$base/cache/hf" HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 HF_HUB_DISABLE_IMPLICIT_TOKEN=1
export TORCH_HOME="$base/cache/torch" CUDA_CACHE_PATH="$base/cache/cuda" LP_NUM_THREADS=4
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export LIBGL_ALWAYS_SOFTWARE=1 __EGL_VENDOR_LIBRARY_FILENAMES=/usr/share/glvnd/egl_vendor.d/50_mesa.json
unset PYTHONPATH PYTHONHOME
if [[ $1 == run ]]; then
    exec "$base/sim-venv/bin/python" -B -u -m easyembodied.pi_study.run
fi
exec "$base/sim-venv/bin/python" -B -u -m easyembodied.pi_study.report "$1"
