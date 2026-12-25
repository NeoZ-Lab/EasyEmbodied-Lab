#!/usr/bin/env bash
# Independent CPU installation. The full Studio and its research assets are optional.
set -euo pipefail
umask 077
cd -P "$(dirname "$0")/.."
export EMBODIED_DATA="${EMBODIED_DATA:-$PWD/data}"
base="$EMBODIED_DATA/games"
actors="$EMBODIED_DATA/playground/policies"
mkdir -p "$base" "$actors" "$EMBODIED_DATA/tmp"
python3 -B -S tools/game_assets.py fetch "$@"
command -v uv >/dev/null || { echo "Install uv to build the game environment." >&2; exit 1; }
py="$base/venv/bin/python"
if [[ ! -x "$py" ]]; then uv venv --python 3.12 "$base/venv"; fi
uv pip install --python "$py" 'mujoco==3.3.7' 'numpy==2.2.6' 'fastapi>=0.115' 'uvicorn>=0.32' 'websockets>=13'
if [[ ! -f "$actors/go2.npz" || ! -f "$actors/g1.npz" ]]; then
  exporter="${GAMES_EXPORT_PYTHON:-$base/converter/bin/python}"
  if [[ -z "${GAMES_EXPORT_PYTHON:-}" ]]; then
    if [[ ! -x "$exporter" ]]; then uv venv --python 3.12 "$base/converter"; fi
    uv pip install --python "$exporter" --torch-backend cpu 'torch>=2.6' 'numpy==2.2.6'
  fi
  if [[ ! -f "$actors/go2.npz" ]]; then "$exporter" -B -m playground.export_go2; fi
  if [[ ! -f "$actors/g1.npz" ]]; then "$exporter" -B -m playground.export_g1; fi
fi
"$py" -B -m easyembodied.games courses
echo "Start the arena with ./studio games serve"
