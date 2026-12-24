# LIBERO · From an episode to a controlled fork

**Author ZZH** · [简体中文](libero.zh-CN.md) · [Project](../README.md) · [Offline budget analysis](../vla_lab/README.md) · [Sources](../AUTHORS.md)

This guide follows one grasp through two possible outcomes. It uses the original LIBERO runner. For the native LeRobot dataset and SmolVLA evaluation, see the [LeRobot guide](lerobot-libero.md).

To explore completed runs, open [analysis.html](../vla_lab/analysis.html) locally. There’s nothing to install. To run a new simulation on Linux, use [`./lab`](../lab). It runs in the foreground, saves results to disk and works without Studio.

Progress messages default to English. Set `export EMBODIED_LANG=zh` for Chinese progress messages. Reports are written in both languages.

## 1. Record a CPU episode

Use a Linux x86-64 environment with Bash, uv, curl, GNU tar and coreutils, flock, FFmpeg with libx264, Mesa software EGL and its DRI drivers. The tested simulator uses Python 3.10.22 and its own [dependency lock](../libero_lab/requirements-sim.txt). Use a short writable path for `EMBODIED_DATA`. A Unix socket path must fit within 107 bytes. Keep the same value throughout the session.

```bash
export EMBODIED_DATA="$PWD/data"
./lab setup
./lab check
./lab run --task 5 --seed 0
```

[Setup](../libero_lab/setup_sim.sh) verifies the fixed [LIBERO source archive](https://github.com/Lifelong-Robot-Learning/LIBERO/tree/8f1084e3132a39270c3a13ebe37270a43ece2a01) against a SHA-256 digest and converts the 50 starts of each of ten spatial tasks to numeric arrays. Dependencies and the approximately 232 MiB archive are downloaded on first use. Use a fresh data directory if a previous installation has another revision. On a headless host, a missing Mesa software device stops this stage. On Debian-like hosts check `libegl-mesa0` and `libgl1-mesa-dri`.

Open the newest complete folder under `$EMBODIED_DATA/episodes/`. Look for `video.mp4`, `trace.jsonl` and `meta.json`. The left and right views show the scene and wrist. The scripted controller reads simulator state. It is useful for checking the cameras, reset and recording pipeline. It provides no evidence about a learned policy.

In our CPU check, the black bowl reached the plate at step 138. The 20 Hz video has 139 frames including reset. To test a same-state fork without a GPU, use a new tag and run the following.

```bash
./lab run --task 5 --seed 0 --fork-at 50 --branches C,A --tag cpu-pair
./lab audit --tag cpu-pair --replay
```

The repeat A should match C. Inspect the fork point and state hashes before comparing outcomes. `--replay` runs the stored commands back through physics. It does not make another model call.

## 2. Optional model installation

Use a separate environment with a compatible NVIDIA driver. The CPU exercise ends above. The following commands install a large CUDA environment and selected checkpoints. Check free space and upstream terms first. The size estimates cover the final weights only. Environments, temporary pieces, caches and recorded episodes require additional space.

| Selection | Approximate size | Use |
| --- | ---: | --- |
| `pi05-jepa` | 11.61 GiB | π₀.₅ with an auxiliary future representation objective |
| `teacher` | 3.77 GiB | Frozen V-JEPA 2.1 target encoder |
| `rua` | 9.66 GiB | Fast-RUA-4B-SFT, constrained tool selection |
| `pi05` | 11.59 GiB | Optional reference policy without the auxiliary objective |

```bash
./lab models pi05-jepa teacher rua
```

The [installer](../inference/setup_models.sh) uses Python 3.12, PyTorch CUDA 12.8, JAX and pinned dependencies. `./lab models --env-only` still downloads dependency sources, the tokenizer and the Python environment. It skips the listed model weights. [Weight manifest](../inference/weights.json) · [Teacher extraction](../inference/teacher_weights.py) · [OpenPI probe](../inference/prepare.py). The probe adds optional feature readout to the local pinned sampler and keeps a backup of that file. Use a dedicated data directory.

## 3. Fork one learned trajectory

```bash
./lab run --policy pi05-jepa --monitor observe --calibration none \
  --task 5 --seed 16 --fault shift --fault-at 40 --fault-steps 8 \
  --fork-at 50 --branches C,A,R --confirm-order --audit-pairs 1 --tag first-pair
./lab audit --tag first-pair
./lab audit --tag first-pair --replay
./lab report --tag first-pair
```

Use `--gpu` with the allowed physical device indices on a shared server. The default allocation checks free memory with room for library overhead. For our A800 check we used the optional `EMBODIED_MEMORY_PROFILE=a800-stream` preset with local, previously installed checkpoints. It moves Fast-RUA layers from host memory as needed. The preset trades latency for peak GPU usage and is specific to the tested model versions and batch size of one. Other hardware and software may produce different timings and choices.

The shift is applied for eight steps from step 40. Step 50 is fixed by the experimenter. This run observes predictions without a fitted detector. **JEPA did not choose the fork time.** The same prefix leads to three continuations.

| Branch | Controller after the fork | Observation in one verification run |
| --- | --- | --- |
| C | Continue the VLA | Success at step 103 |
| A | Repeat the same continuation | Success at step 103 with a matching recorded digest |
| R | Ask Fast-RUA in two menu orders and require agreement | Both selected `inspect`. The tool ran for 10 steps. Success at step 108. |

Open the R trace at step 50. `rua` chose letter A with a normalized candidate score of 0.9669. `order_check` chose letter B with 0.7311. Both letters mapped to the same tool after reversing the menu. These are preferences among available options. They are not calibrated success probabilities. All branches succeeded in this example. The five extra simulation steps exclude inference latency. This check is separate from the [72-episode development study](../vla_lab/README.md).

## 4. Let a trained monitor decide when to intervene

First collect clean episodes and fit a detector for the task, policy and rendering settings. The example below can take significant GPU time. Use separate tags for separate experiments. Each training seed needs a successful nominal trajectory, plus at least two other successful seeds for calibration. Inspect the recorded split. Do not score on those starts.

```bash
./lab run --policy pi05-jepa --monitor observe --calibration none \
  --task 5 --seed 0 --episodes 16 --tag nominal
./lab calibrate --task 5 --tag nominal --train 8 --name t5-clean
./lab run --policy pi05-jepa --monitor adaptive --calibration t5-clean \
  --task 5 --seed 20 --episodes 3 --conditions none,shift,slip \
  --with-control --confirm-order --tag held-out
./lab audit --tag held-out
./lab audit --tag held-out-control
./lab report --tag held-out --reference held-out-control
```

Open `$EMBODIED_DATA/reports/held-out/summary.md` for English or `summary.zh-CN.md` for Chinese. Compare paired full episodes, delays, abstentions, successful rescues and lost successes. A detector that recognizes an unusual observation can still trigger an unhelpful recovery. This protocol is a starting point for a new experiment. Reproducing a particular archived run requires its original settings and inputs.

### What the monitor actually did

Open [the visual monitor](../vla_lab/monitor.html) in your extracted copy. In **Votes split**, π₀.₅-JEPA predicted the features at step 25. The target arrived at 56. The controller checked the error at 60. The color grid shows distances at 576 visual patches. The full-precision signal drives the decision. To compare a single crossing, choose **One spike** and advance from 70 to 75.

[Download the nine matched pairs](libero-task5.csv) or read the three decisions below. On task 5, 14 of 16 clean starts succeeded. We fitted the short predictor on starts 0, 1, 2, 4, 5, 6, 8 and 9, then calibrated thresholds on 10–15. We reserved starts 20–22 for this comparison. Each ran with no disturbance, a lateral command offset (`shift`) and an open-gripper command (`slip`). The [disturbances](../libero_lab/control.py) affect eight commands beginning at step 40. Frame 41 shows the first affected transition.

Both policies succeeded **8/9** times. The [hybrid monitor](../libero_lab/monitor.py) requested Fast-RUA on three occasions. Each time the 90th percentile of the visual patch prediction errors (`p90`) crossed its calibrated limit at two consecutive checks, five steps apart. The ratio in the table is the measured percentile divided by its limit. Both votes refer to tool names after undoing the menu permutation.

| Start and disturbance | Decision step | Previous → current ratio | First / reversed menu | Effect versus continuing the VLA |
| --- | ---: | --- | --- | --- |
| 20 · shift | 70 | 1.0035 → 1.0191 | inspect / inspect | Both succeeded. Inspection added 13 steps in total. |
| 21 · shift | 60 | 1.0311 → 1.0299 | move / inspect | Disagreement returned control immediately. Both succeeded at step 104. |
| 21 · slip | 80 | 1.0303 → 1.0053 | inspect / inspect | Both reached the 220-step limit without success. |

Six calls led to two tool executions. No outcome changed. The nine pairs share **three starts on one task**. They illustrate the cost of a decision and cannot establish a benefit on new tasks.

In the CSV, `same_through` is the last step checked for matching history. `delay_steps` counts from the first affected frame to the decision. Vote scores are rounded to four decimals. Empty vote fields indicate no call. An empty `executed_tool` after two calls indicates disagreement in this run. Use `./lab audit --tag held-out --replay` and repeat for `held-out-control` to check the saved commands in physics.
