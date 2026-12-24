#!/usr/bin/env bash
# Forecast visible XY displacement with frozen V-JEPA features. Author ZZH.
set -euo pipefail
umask 077
if [[ $# != 3 || $2 != /* || $3 != /* || ! $1 =~ ^(run|verify)$ ]]; then
    echo 'Usage: tools/jepa_forecast.sh run|verify ABSOLUTE_REFERENCE ABSOLUTE_OUTPUT' >&2
    exit 2
fi
cd "$(dirname "$0")/.."
ref="$2"
out="$3"
sim="${JEPA_SIM_PYTHON:-${EMBODIED_DATA:-}/playground/venv/bin/python}"
gpu="${JEPA_GPU_PYTHON:-${EMBODIED_DATA:-}/inference-venv/bin/python}"
src="${JEPA_SOURCE:-${EMBODIED_DATA:-}/deps/vjepa2}"
weights="${JEPA_CHECKPOINT:-${EMBODIED_DATA:-}/models/vjepa2_1_vitg_384.safetensors}"
workers="${JEPA_WORKERS:-4}"
export PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export TMPDIR="$out/tmp" XDG_CACHE_HOME="$out/cache" CUDA_CACHE_PATH="$out/cache/cuda"
export TORCH_HOME="$out/cache/torch" HF_HUB_OFFLINE=1 HF_HOME="$out/cache/hf"
args=(-B -u -m easyembodied.jepa_forecast --reference "$ref" --out "$out")
if [[ $1 == verify ]]; then
    export CUDA_VISIBLE_DEVICES=''
    exec "$sim" "${args[@]}" verify
fi
: "${EMBODIED_DATA:?Set EMBODIED_DATA to existing Panda assets}"
: "${CUDA_VISIBLE_DEVICES:?Choose one physical GPU UUID}"
[[ $CUDA_VISIBLE_DEVICES =~ ^GPU-[[:xdigit:]-]{36}$ && $workers =~ ^[1-8]$ ]] || {
    echo 'Choose one physical GPU UUID and 1 to 8 CPU workers' >&2
    exit 2
}
[[ ! -e $out && ! -L $out && -f $ref/freeze.json && -x $sim && -x $gpu && -f $weights && -d $src ]] || {
    echo 'Check the existing reference, installed assets and new output path' >&2
    exit 2
}
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME"
CUDA_VISIBLE_DEVICES='' "$sim" "${args[@]}" fit
CUDA_VISIBLE_DEVICES='' "$sim" "${args[@]}" observe --workers "$workers"
"$gpu" "${args[@]}" predict --source "$src" --checkpoint "$weights"
export CUDA_VISIBLE_DEVICES=''
"$sim" "${args[@]}" measure --workers "$workers"
"$sim" "${args[@]}" report
exec "$sim" "${args[@]}" verify
