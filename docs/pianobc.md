# EasyEmbodied Lab · Learning to play a short phrase

**Author ZZH** · [简体中文](pianobc.zh-CN.md) · [Home](../README.md) · [First piano exercise](piano-setup.md) · [Data contract](training.md)

A finger tries to press a key and gets stuck. Can a robot learn when to let go by watching an expert play?

We train a policy to read the score and decide which of five keys to press with the right hand. It makes that choice at **25 Hz**. G1’s existing controller keeps it upright and uses PD control to move the fingers. MuJoCo handles contact. A note counts when the key actually goes down.

The policy learns the expert’s press requests. It has no access to motor torques, fault flags, hit labels or future physical states.

## Try a trained policy

Once you have trained the compact models below, leave `run` and `learn` set in the same shell. Run the following command and open the printed HTML locally. The report replays your completed simulations. Choose the two audio tracks in turn and compare requested actions, commands reaching the fingers, and the measured note edges.

```bash
export PIANO_BC_MODEL="$run/compact/gru-17/selected"
"$learn" -B -m easyembodied piano --methods auto,retry \
  --policy examples/pianobc.py --out "$run/demo"
```

`17` is the default demonstration seed. The other two training seeds are `41` and `83`. Try `compact/mlp-41/selected`, `compact/score_gru-83/selected`, `act/chunk-17/selected` or `dagger/dagger-17/selected`. Always use a new output folder. The [policy adapter](../examples/pianobc.py) records the policy file hash separately from `manifest.model_sha256`. The latter identifies the checkpoint descriptor and its checksums. The original `auto` and `retry` controllers remain available. No weights are bundled.

## Train from scratch

Use Python 3.12 on Linux. Set `EMBODIED_DATA` to an absolute directory on your data volume and run all commands at the repository root. Follow [G1 setup](piano-setup.md) to install the robot assets. Follow the [LeRobot environment setup](lerobot-libero.md) through `tools/research.sh setup`. The piano runs offline after installation, without SmolVLA, LIBERO assets, a graphics card or API credentials. No data uploads are needed.

By default all stages use the existing CPU environment. For the compact policies only, you can set `PIANO_TRAIN_PYTHON` to a separate Python executable with NumPy and CUDA PyTorch, `PIANO_DEVICE=cuda` and `PIANO_GPU` to one visible GPU ID or UUID before starting. Separate processes read the same validated arrays, keeping the LeRobot environment intact. Set `PIANO_WORKERS` to the number of CPU workers you can spare. The full panel runs thousands of episodes. Start with the [untrained demo](piano-setup.md) for immediate interaction.

```bash
python3 -B -S tools/piano_assets.py check
learn="$EMBODIED_DATA/lab-platform/lerobot-venv/bin/python"
train="${PIANO_TRAIN_PYTHON:-$learn}"
device="${PIANO_DEVICE:-cpu}"
gpu="${PIANO_GPU:-}"
jobs="${PIANO_WORKERS:-2}"
run=$(mktemp -d "$EMBODIED_DATA/lab-platform/piano.XXXXXXXX")
echo "$run"
mkdir -p "$run/tmp" "$run/cache"
export TMPDIR="$run/tmp" XDG_CACHE_HOME="$run/cache" HF_HOME="$run/cache/hf"
export CUDA_VISIBLE_DEVICES="" HF_HUB_OFFLINE=1 HF_DATASETS_OFFLINE=1
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export CUBLAS_WORKSPACE_CONFIG=:4096:8

"$learn" -B -m easyembodied.pianobc collect --out "$run/runs" --workers "$jobs"
"$learn" -B -m easyembodied.data export --source "$run/runs" --out "$run/playing"
"$learn" -B -m easyembodied.pianobc prepare --source "$run/playing" --out "$run/prepared"

CUDA_VISIBLE_DEVICES="$gpu" "$train" -B -m easyembodied.pianobc fit \
  --group compact --source "$run/prepared" --out "$run/compact" --device "$device"
"$learn" -B -m easyembodied.pianobc fit \
  --group act --source "$run/prepared" --out "$run/act" --device cpu
```

[Collection](../easyembodied/pianobc/collection.py) commits a fixed plan before physics. LeRobot 0.7.1 writes and reopens each native dataset. [Preparation](../easyembodied/pianobc/prepare.py) reads train and validation with `LeRobotDataset`, compares every row, label, boundary and clock to the recorded demonstrations, then saves the two verified arrays. The fit process cannot select the test partition through its input loader. Only training data determine normalization and class weights.

### Optional simulation feedback

The three MLPs each perform 288 new episodes on their 72 **training** families. This uses two trained tempi and the same two known nonzero lock lengths at different note positions. A [causal supervisor](../easyembodied/pianobc/feedback.py) labels each state reached by the student using public score time and observed key motion. The student alone chooses the executed actions. The supervisor first has to reproduce all 59,184 training labels. Each MLP continues from its own validation-selected weights with a fresh optimizer. One DAgger round adds 39,456 rows per seed. The original models are preserved.

```bash
"$learn" -B -m easyembodied.pianobc relabel --workers "$jobs" \
  --source "$run/prepared" --base "$run/compact" --out "$run/feedback"
CUDA_VISIBLE_DEVICES="$gpu" "$train" -B -m easyembodied.pianobc postfit \
  --source "$run/prepared" --base "$run/compact" --feedback "$run/feedback" \
  --device "$device" --out "$run/dagger"
```

### Freeze and evaluate

The following commands include the optional DAgger models. Omit `"$run/dagger"` from the array if you skipped them. Use the same groups in both runs.

```bash
models=("$run/compact" "$run/act" "$run/dagger")
"$learn" -B -m easyembodied.pianobc evaluate --workers "$jobs" \
  --models "${models[@]}" --source "$run/playing" \
  --split validation --out "$run/validation"
"$learn" -B -m easyembodied.pianobc report --reference "$run/runs" \
  --source "$run/validation" --out "$run/validation-report"
```

Decide on the evaluation criteria and finish development on validation before opening the test results. A changed policy after inspecting the test split needs a new, independently registered test panel for a fresh claim.

```bash
"$learn" -B -m easyembodied.pianobc evaluate --workers "$jobs" \
  --models "${models[@]}" --source "$run/playing" \
  --split test --out "$run/test"
"$learn" -B -m easyembodied.pianobc report --reference "$run/runs" \
  --validation "$run/validation" --source "$run/test" --out "$run/test-report"
"$learn" -B -m unittest -v easyembodied.tests.test_pianobc
```

`frozen.json` records the selected checkpoints, runner sources and conditions before evaluation. `open_loop.json` measures request prediction on expert states. During [closed-loop evaluation](../easyembodied/pianobc/evaluate.py), each controller gets its own reset and its own physical consequences. Each compressed file in `cases/` records T requests and T + 1 observations. In a learned track, `scores` are five sigmoid outputs and `source` identifies the producer, including queued ACT outputs and the common warm-up. [Report checks](../easyembodied/pianobc/report.py) verify pairing, actual suppression and note matching. Review `episodes.csv` alongside `summary.json`. Durations in recorded traces measure CPU policy calls, excluding simulator integration and rendering.

## What each student learns

| Method | Inputs and decisions |
|---|---|
| Score rule | [Hold for the planned duration](../examples/keys.py), regardless of feedback. |
| Expert | Studio monitors key movement, retries within the scoring window and can skip a late note. |
| MLP | One current observation, two 64-unit tanh layers and five outputs. |
| GRU | Up to eight current and recent observations, a 64-unit recurrent layer and five outputs. Reset every episode. |
| Score GRU | Trained with just the score and clock. Receives neither measured motion nor the previous request. |
| Muted GRU | The trained full GRU receives training means instead of key positions, velocities and finger positions. Previous requests remain. This ablation uses exactly the same weights as the full GRU. |
| ACT | A small LeRobot `ACTPolicy` with score as environment state and 20 robot channels. One encoder and one decoder layer, width 48, four heads. No vision or VAE. Predicts four actions, executes two using the native action queue. We use masked binary cross-entropy on the transformer's logits in place of continuous L1. |
| DAgger-MLP | The same MLP architecture after one round of on-policy relabelling in simulation. |

[Trainer](../easyembodied/pianobc/fit.py) · [Portable policy](../easyembodied/pianobc/policy.py) · [Feedback fit](../easyembodied/pianobc/postfit.py)

- The [32 columns](training.md) contain the score clock, current and next note, key positions and velocities, finger positions and previous requests. The model replaces `(step, phase)` by `(phase, step − phase)` before standardization. The scale floor is 10⁻⁶. Standardized inputs are clipped to ±8. The first 31 actions release all keys. No padded history from a previous episode reaches another performance.
- Each policy predicts five binary requests. The positive weight per key is the training count of negatives divided by positives. AdamW trains for 32 epochs, batch size 1,024. Learning rates are 0.004 for compact students and 0.002 for ACT. The DAgger run adds 12 epochs at 0.001. For each seed, select the epoch and threshold (0.05 through 0.95 by 0.05) maximizing validation request micro-F1. Break ties by lower unweighted validation BCE, then proximity to 0.5.
- Checkpoints include `final` and `selected`, training logs, transformations, model hashes and fixed probe inputs. Compact inference uses NumPy only. ACT uses the upstream CPU runtime. Numerical scores can vary across engines. During this run all 15 selected checkpoints made identical binary decisions on their 32-frame validation probes after export. The largest absolute score difference was 0.000211 or less.

## Study design

The new 120 original, 16-note scores are grouped by family. The plan excludes the earlier pilot and default melody, rejects interval-equivalent phrases and repeated six-note openings, and separates first-note pairs across partitions. A shared fixed-hand rig and short motifs still limit generalization. Each split uses its own native LeRobot dataset. Each expert episode sets simulator seed zero. The three learner seeds control training randomness only.

| Split | Families | Expert episodes | Rows after warm-up |
|---|---:|---:|---:|
| Train | 72 | 432 | 59,184 |
| Validation | 24 | 144 | 19,728 |
| Test | 24 | 144 | 19,728 |

All three cross-split checks find 4,464 duplicate warm-up rows and 2,304 matching 16-frame windows per compared pair in the full records. Excluding the shared warm-up leaves **zero exact duplicate rows and zero exact duplicate 16-frame windows** per pair. This checks evidence at float32 precision and does not establish musical independence.

Each validation or test family sees the same 22 settings. New data are simulated for every method. Primary results average over the six primary conditions and training seeds within each family before taking a mean over families. Paired percentile intervals use 5,000 family bootstrap draws. The independent unit is a score family. Results on tempo, transfer and drop are separate stress tests.

| Panel | What changes |
|---|---|
| Primary | 6 or 10 ticks per note. Fourth note unblocked or locked for 2 or 6 ticks. |
| Transfer | The same tempi. Ninth note locked for 1, 2 or 4 ticks. The 2-tick duration is familiar. |
| Tempo | 8 or 12 ticks per note, with the primary fault choices. |
| Drop | Ninth note. Remove one issued bit at its scheduled start or two ticks later, immediately before the PD controller. Save the original request. If the bit is already zero, report no removal. Compare the exact same unperturbed prefix. |

The ±80 ms scoring window and the F1 ≥ 0.90 episode threshold follow Studio. A late extra note can matter even when both episodes pass. Timing is the absolute onset error for matched notes. Release error uses the observed return below the key threshold relative to the score's planned release. Re-entry records the last measured gap after a miss. Missing values are excluded from their respective means.

## What happened on the held-out scores

**The expert, MLP, GRU, ACT and DAgger-MLP tied on primary note F1.** All four learned policies matched the expert's 0.989247 at each training seed. The gain over the score rule came from avoiding a late extra note. In `test-00-primary-s10-delay6`, C5 was due at tick 62. The score rule sounded it at 68, outside the window, then played the next C5 at 72. The GRU skipped the late strike and played at 72. Both missed the target. F1 was 0.9375 for the rule and 0.9677 for the GRU. This setting accounted for the entire mean gain of 0.005040 over the rule, identical across the 24 families.

The table uses physical onset F1 from `test-report/summary.json` under `groups`. The 528 cases each ran 20 controllers, giving **10,560 test episodes**, plus 10,560 on validation. Each learned method or ablation contributes 432 episodes per six-setting panel and 288 for drop. Each fixed controller contributes 144 and 96 respectively. Validation and test used the same frozen models and runner. All 144 primary expert traces per split matched their demonstrations.

| Controller | Primary | Transfer | Tempo | Drop | Tempo passes |
|---|---:|---:|---:|---:|---:|
| Score rule | 0.984207 | 0.984207 | 0.984207 | 0.984848 | 144/144 |
| Expert | 0.989247 | 0.989247 | 0.989247 | 0.984848 | 144/144 |
| MLP | 0.989247 | 0.989037 | 0.969882 | 0.991688 | 379/432 |
| GRU | 0.989247 | 0.989028 | 0.987389 | 0.983967 | 432/432 |
| Score GRU | 0.984207 | 0.984207 | 0.942696 | 0.984848 | 292/432 |
| Muted GRU | 0.986631 | 0.985568 | 0.961989 | 0.989462 | 378/432 |
| ACT (`chunk`) | 0.989247 | 0.988687 | 0.986000 | 0.984315 | 432/432 |
| DAgger-MLP | 0.989247 | 0.989247 | 0.989173 | 0.990215 | 432/432 |

Only the muted GRU failed a primary episode (431/432 passed). Muting reduced mean primary F1 by 0.002616, with a paired 95% interval of [−0.004396, −0.001182] for muted minus full GRU. On drop the muted version scored higher. Every controller hit the ninth note in every test drop episode. Removing a bit two ticks after onset could still produce an extra strike. Across the test panel there were 250 failed episodes and zero falls.

### What changed after one DAgger round

Pair `mlp-S` with `dagger-S` by case ID and seed S in `test-report/episodes.csv`. The counts below compare episode F1. The intervals resample the 24 families and hold the three trained seeds fixed.

| Panel | Higher / tied / lower | Mean F1 change | Paired 95% interval |
|---|---:|---:|---:|
| Primary | 0 / 432 / 0 | 0.000000 | [0, 0] |
| Transfer | 3 / 429 / 0 | +0.000210 | [0, +0.000420] |
| Tempo | 77 / 355 / 0 | +0.019291 | [+0.015269, +0.023131] |
| Drop | 0 / 274 / 14 | −0.001473 | [−0.002315, −0.000737] |

For seeds **17, 41, 83**, tempo F1 went from **0.988799, 0.988127, 0.932720** to **0.989247, 0.989023, 0.989247**. All 53 newly passing episodes came from seed 83 at 12 ticks per note. In `test-17-tempo-s12-delay2` that MLP hit 9 of 16 notes before post-training and all 16 after. Its open-loop request micro-F1 on the 19,728 expert test frames was 0.999124 both times. Those frames cover the primary tempi only.

At 12 ticks per note, the seed 83 MLP requested D5 at **0 of 225** scheduled D5 starts and missed all 225. After post-training it requested all 225, the controller received 205 at the scheduled tick, and 215 sounded within the window. The remaining ten faced six-tick locks. Seeds 17 and 41 already hit 215/225 before post-training. These counts include repeated conditions on the same 24 melodies.

On primary, requests changed in 11 pairs, yet all 432 delivered command sequences matched. On `test-00-drop-s10-drop2` seed 83, both models hit F5 at tick 112. After the bit was removed at 114 the post-trained policy sounded F5 again at 115, lowering F1 from 1.0000 to 0.9697.

Of the 39,456 added rows per seed, the supervisor disagreed with the student on 72, 119 and 72 respectively. Post-training also added 12 epochs, changed the training distribution and selected new thresholds on validation (0.95 → 0.50 for seed 83). The comparison cannot isolate the effect of the corrected labels alone.

### Reproduction limits

The recorded compact and DAgger runs used an NVIDIA A800, PyTorch 2.9.1+cu128 and NumPy 1.26.4. ACT training and all evaluation used CPU, PyTorch 2.12.1+cpu, NumPy 2.2.6 and LeRobot 0.7.1, with MuJoCo 3.3.7 for physics. Repeating the fits in those environments with the same prepared data and saved feedback reproduced all 15 selected and 15 final checkpoint descriptors, weights and probes byte for byte. The default CPU fit can give different policies. Keep the original checkpoints, `frozen.json` and the indexed traces to check this particular run.

Reconstructing key edges from the test observations (press at ≥0.036 rad, release at ≤0.018 rad) matched all 168,008 onsets across 1,866,240 control ticks. ACT used 116,208 fresh predictions and 114,624 queued actions after warm-up. Eight fresh calls took over 40 ms. The simulation still used their outputs. This measures offline performance on one simulated hand with a fixed reset. The intervals cover variation across score families only.

## Inspect a failure and try one explicit rule

In `validation-01-tempo-s8-delay0` the score `1300443014204304` requests G5 twice at ticks 64 and 72. GRU seed 17 holds G5 from tick 64 through 74. The key never returns to its release position before the second scheduled strike. The second note has no new onset. The score rule releases for two ticks and hits both notes.

This failure suggested a small [hybrid controller](../easyembodied/pianobc/guard.py). If the next note repeats the current key and the network still holds it on the final tick of this slot, force that single bit to zero. Keep the network's original proposal and log `release_guard` as the command source. The GRU sees the actual previous request thereafter. This is an exploratory intervention selected on validation. It leaves the original 20-way comparison intact.

```bash
"$learn" -B -m easyembodied.pianobc.guard --models "$run/compact" \
  --split validation --workers "$jobs" --out "$run/guard-validation"
"$learn" -B -m easyembodied.pianobc.guard --models "$run/compact" \
  --split test --workers "$jobs" --out "$run/guard-test"
```

To try the hybrid in the normal five-key task, set `PIANO_BC_MODEL` to a full GRU directory and substitute [`examples/pianobc_guard.py`](../examples/pianobc_guard.py) in the first command. Use a new output location. Compare its recorded proposals and interventions in the separate hybrid study.

### Did the release guard help overall?

**Mean F1 fell on both splits.** Each guard study independently reran the full GRU and its guarded counterpart for the six tempo settings, giving 432 pairs (864 episodes) per split. Across all 86,400 baseline ticks per split, observations, outputs, requests, delivered commands and onsets matched the main GRU runs exactly. Episode F1 and final states matched too. Wall-clock timing was excluded.

| Summary file | GRU → guard | Higher / tied / lower | Edits / edited episodes |
|---|---:|---:|---:|
| `guard-validation/summary.json` | 0.986527 → 0.985768 | 1 / 422 / 9 | 23 / 20 |
| `guard-test/summary.json` | 0.987389 → 0.986585 | 6 / 411 / 15 | 34 / 33 |

The test change was −0.000804, paired 95% interval [−0.001626, −0.000066]. Both sides passed 432/432. All 34 edits occurred at eight ticks per note. Including later feedback, delivered commands differed on 118 ticks. Compare seed 17 on `test-22-tempo-s8-delay0` and `test-22-tempo-s8-delay2`. The same release at tick 63 produced an extra E5 at 64 in the clean case, where tick 62 already counted. With the two-tick lock it restored a missing E5 at 64. This exploratory rule stays separate from the main comparison.

### Compare two validation phrases

The examples below use the **CUDA-trained GRU 17** with descriptor SHA-256 `768e64bd5b7df98d36825eaed0c49a1a073c5a912bc685c63d549fee7b88547f`. Keep that checkpoint for exact replay. Re-fitting with the CPU defaults is a separate experiment. On this machine the independently CPU-trained GRU 17 gave F1 0.9412 → 0.9143 and 0.9697 → 0.9697 on the two phrases. Your run may differ.

On `1300443014204304` the guard releases G5 on tick 71. The next strike registers and F1 goes from **0.9677 to 1.0000**. On another validation score, `3013203302311430`, F5 sounds on tick 86. That already satisfies the note due at 88. Releasing at 87 causes a second onset at 88, which counts as an extra note. F1 drops from **1.0000 to 0.9697**. Both runs still pass the episode threshold. Compare the four generated reports with the same GRU weights.

```bash
export PIANO_BC_MODEL="$run/compact/gru-17/selected"
for phrase in 1300443014204304 3013203302311430; do
  cfg="$run/$phrase.json"
  python3 -B -S - "$phrase" >"$cfg" <<'PY'
import json, sys
with open("examples/piano.json") as f:
    cfg = json.load(f)
cfg["methods"] = ["auto"]
cfg["parameters"].update(melody=sys.argv[1], steps=[8], conditions=["clean"])
print(json.dumps(cfg))
PY
  for policy in pianobc pianobc_guard; do
    "$learn" -B -m easyembodied "$cfg" --policy "examples/$policy.py" \
      --out "$run/$phrase-$policy"
  done
  python3 -B -S tools/compare_runs.py "$run/$phrase-pianobc" "$run/$phrase-pianobc_guard"
done
```

Check `metrics.clean.B.changed` for `clean-8-0`. Both reports share `model_sha256` and differ in `policy_sha256`. The success-based `wins` and `losses` stay empty. Compare `mean_f1` and the actual extra or missed note.
