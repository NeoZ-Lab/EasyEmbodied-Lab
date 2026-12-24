#!/usr/bin/env bash
# A paired, local-only V-JEPA study. Author ZZH.
set -euo pipefail
umask 077
if [[ $# != 2 || $2 != /* ]]; then
    echo 'Usage: tools/jepa_study.sh run NEW_ABSOLUTE_DIR | verify ABSOLUTE_DIR' >&2
    exit 2
fi
: "${EMBODIED_DATA:?Point EMBODIED_DATA at your local simulation assets}"
[[ $EMBODIED_DATA == /* ]] || { echo 'Use an absolute EMBODIED_DATA path' >&2; exit 2; }
cd "$(dirname "$0")/.."
out="$2"
sim="${JEPA_SIM_PYTHON:-$EMBODIED_DATA/playground/venv/bin/python}"
gpu="${JEPA_GPU_PYTHON:-$EMBODIED_DATA/inference-venv/bin/python}"
src="${JEPA_SOURCE:-$EMBODIED_DATA/deps/vjepa2}"
weights="${JEPA_CHECKPOINT:-$EMBODIED_DATA/models/vjepa2_1_vitg_384.safetensors}"
workers="${JEPA_WORKERS:-4}"
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export TMPDIR="$out/tmp" XDG_CACHE_HOME="$out/cache" CUDA_CACHE_PATH="$out/cache/cuda"
export HF_HUB_OFFLINE=1 HF_HOME="$out/cache/hf" TORCH_HOME="$out/cache/torch"
args=(-B -u -m easyembodied.jepa_study --out "$out")
if [[ $1 == verify ]]; then
    export CUDA_VISIBLE_DEVICES=''
    "$sim" "${args[@]}" verify
    exec "$sim" -B -m easyembodied.jepa_study.page --out "$out" --verify
fi
[[ $1 == run && ! -e $out && ! -L $out ]] || { echo 'Choose run and a new output directory' >&2; exit 2; }
: "${CUDA_VISIBLE_DEVICES:?Choose one free GPU}"
[[ $CUDA_VISIBLE_DEVICES != *,* && $workers =~ ^[1-8]$ ]] || { echo 'Select one GPU and 1 to 8 workers' >&2; exit 2; }
[[ -x $sim && -x $gpu && -f $weights && -f $src/app/vjepa_2_1/models/vision_transformer.py ]] || {
    echo 'Check the two Python environments, source and checkpoint paths' >&2
    exit 2
}
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME"
model=(--source "$src" --checkpoint "$weights" --batch 8)
CUDA_VISIBLE_DEVICES='' "$sim" "${args[@]}" register
for split in train validation; do
    CUDA_VISIBLE_DEVICES='' "$sim" "${args[@]}" collect "$split" --workers "$workers"
done
"$gpu" "${args[@]}" fit "${model[@]}"
CUDA_VISIBLE_DEVICES='' "$sim" "${args[@]}" collect test --workers "$workers"
"$gpu" "${args[@]}" predict "${model[@]}"
export CUDA_VISIBLE_DEVICES=''
"$sim" "${args[@]}" replay --workers "$workers"
"$sim" "${args[@]}" report
"$sim" "${args[@]}" verify
"$sim" -B -m easyembodied.jepa_study.page --out "$out"
"$sim" -B -m easyembodied.jepa_study.page --out "$out" --verify
