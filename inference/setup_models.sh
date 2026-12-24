#!/usr/bin/env bash
# Install dependencies and public policy checkpoints without changing the global Python environment.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
if [[ "$#" -eq 0 ]]; then
    echo 'Choose --env-only or one or more models explicitly. See docs/libero.md.' >&2
    exit 2
fi
for selection in "$@"; do
    case "$selection" in
        --env-only|teacher|pi05|pi05-jepa|rua) ;;
        *) echo 'Usage: ./lab models [--env-only | pi05-jepa teacher rua pi05]' >&2; exit 2 ;;
    esac
done
D=$EMBODIED_DATA
V=$D/inference-venv
cache=$D/cache/sources
mkdir -p "$D"/{run,models,deps,tmp,logs,config,cache/jax,cache/cuda} "$cache"
exec 9>"$D/run/setup-models.lock"
flock -n 9 || { echo "Another model installation is running"; exit 1; }

download_checked() {
    local uri=$1 dest=$2 sha=$3
    if [[ ! -f "$dest" ]]; then
        curl -fsSL --retry 3 --connect-timeout 25 --max-time 300 -o "$dest.partial" "$uri"
        printf '%s  %s\n' "$sha" "$dest.partial" | sha256sum --check -
        mv "$dest.partial" "$dest"
    fi
    printf '%s  %s\n' "$sha" "$dest" | sha256sum --check -
}
install_source() {
    local name=$1 repo=$2 revision=$3 sha=$4
    local dst="$D/deps/$name" tarball="$cache/$revision.tar.gz" stamp="$D/deps/$name/.release"
    if [[ -d "$dst" ]]; then
        if [[ ! -f "$stamp" || "$(cat "$stamp")" != "$revision" ]]; then
            echo "Check $dst against $revision before continuing" >&2
            exit 1
        fi
        return
    fi
    download_checked "https://codeload.github.com/$repo/tar.gz/$revision" "$tarball" "$sha"
    local stage
    stage=$(mktemp -d "$D/tmp/$name.XXXXXXXX")
    tar -xzf "$tarball" --no-same-owner --strip-components=1 -C "$stage"
    echo "$revision" > "$stage/.release"
    mv -T "$stage" "$dst"
}
install_source openpi-jepawam SpriteWithoutIce/openpi_jepawam cdf8413f59af3e59fea8e899f90c3d6bc8f9125f \
    17e44389c5badecb74592a67200fd6047575e7c15faffa1f19f6fb166841e1e0
install_source vjepa2 facebookresearch/vjepa2 204698b45b3712590f06245fbfba32d3be539812 \
    e7e9c554c67e72c2c6884d751f4731bbf25d0d203b01d4b367b5157371b13ee1
install_source Fast-RUA roboterax/Fast-RUA 76cde4285fe89b47512dc12028fde914704b1dfa \
    5c845479f2851d6ea14762c6afbfdea15ad11cc82550e30ee59801c0097936d6
download_checked 'https://storage.googleapis.com/big_vision/paligemma_tokenizer.model' \
    "$D/models/paligemma_tokenizer.model" 8986bb4f423f07f8c7f70d0dbe3526fb2316056c17bae71b1ea975e77a168fc6

if [[ ! -x "$V/bin/python" ]]; then uv venv --python 3.12 "$V"; fi
py="$V/bin/python"
if ! "$py" -B -c 'from importlib.metadata import version; assert version("torch")=="2.9.1+cu128" and version("torchvision")=="0.24.1+cu128"' 2>/dev/null; then
    uv pip install --python "$py" --index-url https://download.pytorch.org/whl/cu128 torch==2.9.1 torchvision==0.24.1
fi
uv pip install --python "$py" -r inference/requirements.txt
uv pip check --python "$py"
"$py" -B -m inference.prepare
for model in "$@"; do
    case "$model" in
        --env-only) ;;
        teacher) "$py" -B -u -m inference.teacher_weights ;;
        pi05|pi05-jepa|rua) "$py" -B -u -m inference.fetch "$model" ;;
        *) echo "usage: ./lab models [--env-only | pi05-jepa teacher rua pi05]" >&2; exit 2 ;;
    esac
done
