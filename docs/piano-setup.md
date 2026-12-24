# EasyEmbodied Lab · Play five keys with G1

**Author ZZH** · [简体中文](piano-setup.zh-CN.md) · [Home](../README.md)

G1 stands at a piano with its right hand over C5–G5. Run the 16-note phrase in MuJoCo and watch one key. A policy tells each finger to press or release 25 times a second. The PD controller moves the joints. A note starts only when the key travels far enough.

You can run this on CPU without a trained policy, Studio server, private dataset or API key.

## Run on CPU

From the repository root, use a Bash shell and `uv`. This example creates a temporary data directory. For persistent use, assign `EMBODIED_DATA` to a fresh directory on your data volume instead. Keep it set in the same shell for every command.

```bash
export EMBODIED_DATA="$(mktemp -d)"
uv venv --python 3.12 "$EMBODIED_DATA/venv"
source "$EMBODIED_DATA/venv/bin/activate"
uv pip install -r panda_lab/requirements.txt
python -B -S tools/piano_assets.py fetch
python -B -S tools/piano_assets.py check
python -B -m easyembodied piano --policy examples/keys.py --out "$EMBODIED_DATA/reports/piano"
```

Already in a clean Python 3.12 environment with pip? Use `python -m pip install -r panda_lab/requirements.txt` in place of the three `uv` and activation lines. These [two shared dependencies](../panda_lab/requirements.txt) are MuJoCo 3.3.7 and NumPy 2.2.6. No Panda meshes are needed.

Open the printed `index.html` locally. This bilingual report inspects the completed run. Use a **new** `--out` path for each run. To try your own policy, copy [the five-key example](../examples/keys.py), edit `choose(obs)`, and pass the file using `--policy`. Only run Python files you trust.

## What to compare

The [default experiment](../examples/piano.json) pairs the same score, tempo and starting pose across methods. Inspect the fourth note in the two delayed cases. Separate the request (`intent`), delivered command (`applied`) and measured note edge (`onsets`). The hidden actuator delay is unavailable to the policy. Matching accepts an onset up to two ticks early or late.

| Note F1 on the default phrase | Clean | 2 ticks blocked | 6 ticks blocked |
|---|---:|---:|---:|
| `auto` · retry inside the timing window | 1.0000 | 1.0000 | 0.9677 |
| `direct` · skip a missed note | 1.0000 | 0.9677 | 0.9677 |
| `retry` · keep pursuing a late note | 1.0000 | 1.0000 | 0.9375 |
| `examples/keys.py` · hold by score phase | 1.0000 | 1.0000 | 0.9677 |

In the six-tick case, `retry` misses a note and produces an extra late onset. All four methods still pass the 0.90 episode threshold. These measurements cover one phrase on Linux x86-64 with seed 0. Generalization requires more pieces. For a frame-by-frame comparison with the existing simulator across four tempos and three native methods, run `python -B tools/check_parity.py --task piano --require-all`. The check covers 36 episodes and includes the final observation after every command stream.

## Assets and offline use

[The installer](../tools/piano_assets.py) reads exactly 31 upstream files from [Unitree RL Gym at commit 276801e](https://github.com/unitreerobotics/unitree_rl_gym/tree/276801e46c5d433564f24658bac64f254b7d2d4b/resources/robots/g1_description). It checks the byte length and SHA-256 of `g1_23dof.xml`, its 29 referenced meshes and the [upstream BSD 3-Clause license](https://github.com/unitreerobotics/unitree_rl_gym/blob/276801e46c5d433564f24658bac64f254b7d2d4b/LICENSE). Together they occupy 20,080,878 bytes. The files remain outside the project distribution. Keep the upstream notice and terms with them.

For an offline install, replace the download command above with `python -B -S tools/piano_assets.py fetch --from-dir /path/to/unitree_rl_gym`. Supply the repository root containing `LICENSE` and `resources/`. After installation the simulation and checks work offline. The installer verifies an existing `$EMBODIED_DATA/playground/deps/unitree_rl_gym` in place and preserves all other files. If a required file differs or is missing, use a separate data directory and a matching source. No existing installation is repaired or overwritten.
