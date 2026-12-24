# EasyEmbodied Lab · Demonstrations and the next experiments

**Author ZZH** · [简体中文](training.zh-CN.md) · [Home](../README.md) · [Run an experiment](experiments.md)

**What ran.** We collected 48 MuJoCo piano episodes from the existing expert, retaining all 8,064 raw actions. After excluding shared warm-up steps, we wrote three native LeRobot datasets and verified all 6,576 playing rows. The right hand stayed in one position. These are development examples for checking data and code. The [later studies](phase4.md) used separate registrations. This small export remains a data check.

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

Expected output is `3288 (16, 32) (16, 5)`. Each row here represents one control tick. When using a sequence policy, obtain windows **within each episode** and mask padded targets. See the [collector](../easyembodied/data.py), [score plan](../examples/collection.json), [measurement code](../easyembodied/piano.py) and [input checks](../easyembodied/tests/test_data.py).

### What the example measures

Each original 16-note melody appears at intervals of 6 and 10 control ticks at 25 Hz. At each tempo the same expert plays a clean episode and two variants with a two-tick or six-tick actuator block on the fourth note. The seed is fixed at zero. The controller reads a public score and feedback, while a separate actuator applies the delay. G1 standing, joint PD and key contacts remain in the simulator.

| Partition | Melody families | Episodes | Raw actions | Boundary observations | Playing rows |
|---|---:|---:|---:|---:|---:|
| Train | 4 | 24 | 4,032 | 4,056 | 3,288 |
| Validation | 2 | 12 | 2,016 | 2,028 | 1,644 |
| Test for this pipeline check | 2 | 12 | 2,016 | 2,028 | 1,644 |
| Total | 8 | 48 | 8,064 | 8,112 | 6,576 |

All 48 episodes met the original F1 ≥ 0.9 criterion. **That score hides 16 missed notes.** The expert recovered all 16 short delays. It missed the blocked note on all 16 long delays, yielding 15 of 16 targets per run and F1 of 0.9677. It stopped requesting that press after three ticks. The six-tick block therefore suppressed three requested actions. Count actuator blocks, requests, actual key edges and final success separately.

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

All original cross-partition matches ended by source tick 30, before the first requested note. Counting this common warm-up could inflate accuracy on releases. **Zero exact matches during play does not prove independence.** The short score fragment `0312` occurs in all three partitions, and fault variants within a family share prefixes. Compare the score lineage and raw trajectories as well. A shared parent or copied episode is a split violation. Investigate repeated local steps in context before drawing a conclusion.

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

The [old collector](../playground/collect.py) repeatedly chose the same clean performance for seeds congruent to 1 modulo 8. Across [the original split](../playground/train_predictor.py), the exact same full observation and command arrays occurred 15 times. Seeds 1001, 1009, …, 1113 contributed ten copies to train, two to validation and three to test. Hashing shapes, dtypes and bytes found 102 distinct pairs in 116 files. The new `audit.json` quarantines **all 15 copies**, leaving 70, 14 and 17 exact singletons in their original partitions. These are mostly manual excitation streams for diagnostics. No files, old training commands or checkpoints were changed. The existing predictor remains a historical baseline with contaminated evaluation. The 101 singletons lack the score lineage required for new generalization claims.

## Stage four · implementation and original plan

The main [piano study](pianobc.md) used 120 score families and 720 LeRobot episodes. It trained compact policies, native LeRobot ACT and a DAgger round. [PPO](piano-rl.md) subsequently trained a retry gate on 1,536 new simulations, keeping the GRU fixed. Its evaluation reused the earlier held-out families, so it is a stress test on known material. The [Panda forks](intervention.md) and [adaptive scheduler](amma.md) each use separate held-out layouts. The historical design below explains the sequence. Consult the individual guides for the actual training commands, data partitions, exceptions and results.

The [force pilot](results.md) exposed reset families 900–911 and all nine forces per family. Reserve every descendant for development and exclude them from future tests. Compare displacement, prediction error and both under matched sensor access. Estimate rescues separately from time saved on joint successes. The scan penalty slider explores sensitivity. Measure actual sensing and compute latency before setting a scheduling cost. Unmatched votes only evaluate the fallback.

1. **Learn the five presses.** Use the native LeRobot training path and a small policy extension. Compare a score-only rule, a per-frame MLP and an eight-tick GRU with the same preview, then test ACT action chunks. Fit binary loss weights on train, select thresholds on validation, and retain the final and selected checkpoint with feature order, transforms, hashes and a fixed input example. During rollout the learner replaces the score expert. Standing and finger PD stay fixed. Compare open-loop press error with closed-loop onset F1, timing, releases, re-entry and falls. Remove one press experimentally and ablate feedback.
2. **Estimate the value of intervening.** Collect new Panda layouts with a clean and shifted variant of each physical parent. Freeze the old 48 cases for regression. At a task-defined opportunity seal the causal input, fork the same snapshot, and measure continuing and rechecking. On training groups fit the paired difference `ΔU = U(recheck) − U(continue)`. Define utility as terminal success minus prespecified time, action, sensing, inference and safety costs, with a fixed deadline charge for failure. Report unweighted components too. The cost of inspecting once cannot be inferred from equal simulated durations. Keep pre-decision depth and age, raw residual, forecast origin and due tick, threshold, validity and clipped historical prompt as distinct fields. A capped six is censored. Never reconstruct it as an exact residual. Compare always, never, visible motion only, prediction only and the learned value. No future fork or true object pose enters inference.
3. **Decide whether to call a model.** Compare a fixed cadence, a cheap threshold and an estimated gain over the best immediately available action. Use a separate call cost when it is absent from the utility above. Reject expired results or those from another episode or branch. Log issue, completion, deadline, model revision, cost, proposed action, owner and actual command. Give each controller exclusive control of its actuator at each tick. At 25 Hz use a 40 ms command period. Slower models may advise later opportunities. Compare equal-budget schedules and native throughput separately. AMMA is one experimental method. Compare against independent policies and remove one component at a time.
4. **Post-train with simulation feedback.** Run the frozen learner on training families. Re-query the expert at visited states, including misses, for a DAgger-style update. Learn predictive residuals and recovery from training-only failures and matched successful controls. Freeze the initial skill before testing PPO over retry, skip or recheck choices. Reward measured progress and physical note edges with penalties for errors, latency and instability. Validate rollback against the unchanged skill. Keep failures and vetoes even when a run times out.

**Before reporting a gain**, create a fresh panel. The example's test partition has already been inspected. A first exploratory target per task is 120 families split 72/24/24, with three independent training seeds and a prespecified budget. Determine a confirmatory sample size using development variance. Split before drawing windows. Keep every descendant of a scene, melody, snapshot and relabeled trajectory in its original group. Hold out new layouts, scores and delays. Report paired rescues and harms, unnecessary interventions among baseline successes, extra actions, elapsed time, latency percentiles, missed deadlines, memory and task-specific metrics. Aggregate within families, then bootstrap whole families for 95% intervals. Keep negative results and a record of any later change to the test protocol.
