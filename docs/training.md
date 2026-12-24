# EasyEmbodied Lab · Demonstrations and the next experiments

**Author ZZH** · [简体中文](training.zh-CN.md) · [Home](../README.md) · [Run an experiment](experiments.md)

Before training a policy, we checked whether a saved example still described the same key press after a round trip through LeRobot. The expert played 48 MuJoCo episodes with the right hand in one position. The full recordings contain 8,064 actions. We left out the shared warm-up, wrote 6,576 playing steps to three LeRobot datasets and checked every row on readback. These examples were for development. The [later studies](phase4.md) used their own plans and data splits.

## Collect and read a batch

From the checkout root, set `EMBODIED_DATA` to your external data directory. Use the Python environments for [G1 piano](experiments.md) and [LeRobot](lerobot-libero.md). Adjust `sim` and `learn` if your environments are elsewhere. The simulator needs its G1 model and assets. This pilot requires no network, GPU, API key or Hub upload.

```bash
sim="$EMBODIED_DATA/playground/venv/bin/python"
learn="$EMBODIED_DATA/lab-platform/lerobot-venv/bin/python"
export HF_HOME="$EMBODIED_DATA/lab-platform/cache/huggingface"
export HF_HUB_OFFLINE=1 HF_DATASETS_OFFLINE=1 CUDA_VISIBLE_DEVICES=""
mkdir -p "$EMBODIED_DATA/datasets"
pilot=$(mktemp -d "$EMBODIED_DATA/datasets/piano.XXXXXXXX")
echo "$pilot"

"$sim" -B -m easyembodied.data collect --out "$pilot/runs"
"$learn" -B -m easyembodied.data export --source "$pilot/runs" --out "$pilot/playing"
```

Keep `runs` beside `playing`. The original runs hold the final observations and execution history. A complete export has `playing/verified.json`. Existing output directories are never replaced. Read only the training split when fitting a policy.

```bash
"$learn" -B - "$pilot/playing/train" <<'PY'
import sys
from torch.utils.data import DataLoader
from lerobot.datasets.lerobot_dataset import LeRobotDataset

ds = LeRobotDataset("local/piano-train", root=sys.argv[1], video_backend="pyav")
batch = next(iter(DataLoader(ds, batch_size=16)))
print(len(ds), tuple(batch["observation.state"].shape), tuple(batch["action"].shape))
PY
```

You should see `3288 (16, 32) (16, 5)`. The training split has 3,288 rows. The first batch has 16 rows, each with 32 observation values and 5 press requests. When training on sequences, keep each window **inside a single episode** and mask padded targets. See the [collector](../easyembodied/data.py), [score plan](../examples/collection.json), [measurements](../easyembodied/piano.py) and [input checks](../easyembodied/tests/test_data.py).

### What the example measures

The controller runs at 25 Hz. We played each 16-note phrase at two speeds, leaving 6 or 10 control ticks per note. At each speed the expert played three times. The first run had no jam. In the other two, the fourth note was blocked for two or six ticks. The seed stayed at zero.

The expert could see the score and the feedback that had already arrived. The actuator applied the jam separately. MuJoCo simulated G1’s stance, finger PD control and contact with the keys.

| Partition | Melody families | Episodes | Raw actions | Boundary observations | Playing rows |
|---|---:|---:|---:|---:|---:|
| Train | 4 | 24 | 4,032 | 4,056 | 3,288 |
| Validation | 2 | 12 | 2,016 | 2,028 | 1,644 |
| Test for this pipeline check | 2 | 12 | 2,016 | 2,028 | 1,644 |
| Total | 8 | 48 | 8,064 | 8,112 | 6,576 |

**All 48 episodes passed, yet the robot missed 16 notes.** The pass mark was F1 ≥ 0.9. The expert recovered all 16 two-tick jams. On each of the 16 six-tick jams it missed the blocked note, hit 15/16 and scored 0.9677.

A six-tick jam blocked just three press requests because the expert stopped trying after three ticks. That’s why we record how long a key was blocked, what the controller requested, which notes sounded and whether the episode passed.

### Which steps enter learning

The controller reads boundary `t` and issues the request for `t + 1`. Keep the request if `t + 1 >= first_onset`. The first **scheduled** onset is frame 32 even if the key sticks. The cutoff uses the score alone. The first exported row therefore uses the original observation at `t = 31` with the original first press, including feedback from the 31 warm-up ticks. A local row `i` corresponds to source tick `i + source_tick_offset`, with offset 31 and a local timestamp of `i / 25` seconds. The following physical state remains at `i + 32` in the source stream.

All 1,488 warm-up requests were releases. They remain available for replay in `runs`. They contribute no supervised targets or normalization statistics. During closed-loop evaluation run those same 31 neutral ticks before handing control to the policy. Start its recurrent state and masks as in training, without resetting the simulator. An older full-length `native` export can be kept for diagnosis. Use `playing/train` for training. Every new state and action matched its corresponding full-length row.

### Check for repeated rows and windows

`playing/verified.json` reports the number of query occurrences with at least one exact match in the reference partition. Each row concatenates the 32 observable values and five requested presses as little-endian float32 bytes. A window requires 16 consecutive rows in order within a single episode, stride one and no padding. Multiple reference matches count once per query.

| Query compared with reference | Raw rows | Playing rows | Raw windows | Playing windows |
|---|---:|---:|---:|---:|
| Validation against train | 324 / 2,016 | 0 / 1,644 | 144 / 1,836 | 0 / 1,464 |
| Test against train | 372 / 2,016 | 0 / 1,644 | 192 / 1,836 | 0 / 1,464 |
| Test against validation | 276 / 2,016 | 0 / 1,644 | 96 / 1,836 | 0 / 1,464 |

All matching windows across splits in the full recordings end by `t = 30`, before the first press request. Including the shared warm-up would make it easy to score well by predicting releases.

After warm-up, no complete row repeats across splits. Related music can still overlap. The short passage `0312` occurs in all three splits, and variants of a piece share the steps before a fault. Check the original scores and trajectories. Copies of the full run and variants of one parent must stay together. A repeated passage needs a closer look at its source.

### A row is a decision before actuation

| Field | Meaning |
|---|---|
| `observation.state` | 32 float32 values. Columns 0–1 are the interval and phase in ticks. Columns 2–11 are two five-way one-hot vectors for the current and next score slot, with zero indicating silence. Columns 12–31 are four groups of five covering key angle in radians, key speed in radians per second, finger angle in radians and the previous requested press. |
| `action` | Five binary intentions encoded as float32 in C5, D5, E5, F5, G5 order. The policy learns to request a press even if a downstream block prevented execution. |
| `runs/run-*.json` | Each stream holds T+1 observations and T intentions. Each transition also records the applied command and the onsets observed after stepping. The terminal observation has no invented last action. Timing, faults, future outcomes, seed and case identity stay outside the input vector. |
| `runs/manifest.json` | Joins the split and local episode index to the original run, trial, parent, reset plus score, exact trajectory hash, step count and blocked requests. |
| `playing/verified.json` | Written after reopening each split with `LeRobotDataset`, checking every state, label, episode and timestamp, and recomputing its means and standard deviations. Compare the canonical `examples_sha256` and `stats_sha256` across runs. The collection digest includes timing and source evidence, so it can differ. |

The [writer](../easyembodied/data.py) uses LeRobot 0.7.1 `create`, `add_frame`, `save_episode` and `finalize`. Train, validation and test have separate roots and separate `meta/stats.json` files. **Fit and export normalization from train only.** Use the same frozen transforms on validation and test. The extra checks on their local metadata are integrity checks. No normalization parameters are pooled. Two collections matched on all 48 trajectory hashes. Two exports of the playing intervals from the same records produced byte-identical verification reports. The native files remain local.

## Prevent split leakage

Register the parent and partition before collecting or looking at outcomes. The example groups by parent, full pitch and scale-degree intervals, the first six notes' degree intervals, common reset plus score, and exact observation–intent trajectory including the terminal observation. A conflict on any shared key rejects the plan or export. This keeps connected variants together even when a seed, tempo, fault, transposition or file name changes. The opening check is deliberately conservative. This rule covers the fixed 16-slot score. Later arrangements, fragments and near-duplicates need source lineage plus a separate similarity audit. A shared idle posture alone identifies no song.

The collector also checks the score window, clock, previous request, T+1 alignment and action hashes. In copies of the pilot runs, it rejected injected private fault fields, an early score preview, a shifted action, a changed outcome summary and a shared parent across splits. The source manifest catches accidental changes. It is not a trust boundary for untrusted files.

**Legacy audit, optional.** Only run this command if you already have the original 116 state-prediction streams.

```bash
"$sim" -B -m easyembodied.data audit \
  --source "$EMBODIED_DATA/playground/training/state-v2/piano" --out "$pilot/legacy"
```

The [old collector](../playground/collect.py) played the same clean phrase whenever the seed gave remainder 1 on division by 8. In the [original split](../playground/train_predictor.py), seeds 1001, 1009, …, 1113 produced identical observations and commands. Ten copies went into training, two into validation and three into testing. The old test score therefore mixes in examples the predictor had already seen.

Hashing the array shapes, types and bytes gave 102 distinct pairs across 116 files. The new `audit.json` sets aside **all 15 copies**, leaving 70, 14 and 17 unique trajectories in the original partitions. We kept the old datasets, training commands and weights intact. Most remaining trajectories came from manual tests. The 101 records lack the score history needed to evaluate performance on new music. Treat the earlier results as historical.

## Stage four · implementation and original plan

The main [piano study](pianobc.md) used 120 score families and 720 LeRobot episodes. It trained compact policies, native LeRobot ACT and a DAgger round. [PPO](piano-rl.md) subsequently trained a retry gate on 1,536 new simulations, keeping the GRU fixed. Its evaluation reused the earlier held-out families, so it is a stress test on known material. The [Panda forks](intervention.md) and [adaptive scheduler](amma.md) each use separate held-out layouts. The historical design below explains the sequence. Consult the individual guides for the actual training commands, data partitions, exceptions and results.

The [force pilot](results.md) exposed reset families 900–911 and all nine forces per family. Reserve every descendant for development and exclude them from future tests. Compare displacement, prediction error and both under matched sensor access. Estimate rescues separately from time saved on joint successes. The scan penalty slider explores sensitivity. Measure actual sensing and compute latency before setting a scheduling cost. Unmatched votes only evaluate the fallback.

### Teach G1 which keys to press

Give every policy the same preview of the score. Compare a score-only rule, an MLP that sees one frame and a GRU that sees eight ticks. Then try ACT, which proposes several steps at a time. Use LeRobot’s training tools and policy interface where they fit.

Set binary cross-entropy weights on the training data and choose the press threshold on validation. Save both the last checkpoint and the one chosen on validation, along with feature order, transforms, hashes and a fixed example input.

Let the learner replace the expert’s press requests. Keep the stance and finger PD controller fixed. Compare errors on recorded inputs with the onset F1, timing, release, return to the beat and falls when the robot actually plays. Drop a press on purpose. Repeat with feedback hidden to see whether the policy uses it.
### Estimate what a second measurement is worth

Keep the original 48 Panda cases as regression tests. In new layouts, pair each undisturbed trial with one where the cup moves. Save only what the robot knows at decision time. From that state, run both choices to the end. The policy has no access to the outcomes or the simulator’s exact object pose.

Fit `ΔU = U(recheck) − U(continue)` on the training groups. Start with task success and deduct the agreed costs for time, actions, sensing, inference and safety. Charge failures at a fixed deadline. Report the raw measurements too. Equal simulated durations don’t tell us whether a second measurement was free.

Store the depth reading and its age, raw error, issue and due ticks of the prediction, threshold, validity flag and the earlier clipped prompt value separately. A recorded six means at least six. The exact peak is unknown.

Compare the learned rule with always checking, never checking, using visible motion alone and using predictions alone.
### Decide when to call another model

Compare a regular schedule with a simple threshold and an estimate of how much a call could improve on the best available action. Deduct the cost of the call if it hasn’t already been counted. Test AMMA against independent policies under equal budgets, then remove one component at a time. Measure unrestricted throughput separately.

At 25 Hz the controller has 40 ms for each command. Give each actuator only one source of commands at a time. A slow model can advise on a later decision. Discard late replies and replies from other branches or trials. Record when you asked, when the reply arrived, its deadline, model revision and cost, who chose the action, what the model suggested and what the controller sent.
### Train on situations the learner encounters

Freeze the first policy and run it on training cases. Ask the expert to label states the policy reaches, including failures. Add those examples to the demonstrations for a DAgger update. Use only training failures and their matched successes to learn prediction errors and recovery.

With the original skill fixed, try training PPO to retry, skip or recheck. Reward measured progress and key onsets. Penalize mistakes, latency and instability. Keep the original skill available and test the switch back to it. Record failures and rejected suggestions even if the trial times out.

### Check a proposed improvement

We’ve already examined this test set. Use fresh cases to confirm any improvement. For an initial experiment, try 120 independent families per task, split 72/24/24, with three training seeds and a budget fixed in advance. Use variation on the development set to decide how many cases the confirmation needs.

Split before drawing sequences. Keep each scene, score, snapshot and relabeled trajectory with its original family. Report unseen layouts, scores and delays separately.

From each matched start, count failures prevented, successes lost and checks on tasks that would already have succeeded. Include extra actions, elapsed time, latency percentiles, missed deadlines, memory use and task metrics. Aggregate within families before resampling whole families for 95% intervals. Keep negative results and record changes to the test protocol.
