# SmolVLA × LIBERO · Which inputs change the next action?

**Author ZZH** · [简体中文](vla-inputs.zh-CN.md) · [Design](../easyembodied/vla_inputs/protocol.py) · [CUDA runner](../easyembodied/vla_inputs/runner.py) · [Audit](../easyembodied/vla_inputs/audit.py)

In the [replanning experiment](vla-study.md) we changed how often the robot looked at its surroundings. Here we pause at one observation. If you cover the wrist camera, change the instruction or draw fresh noise, how much does the next command change?

Only the original policy’s commands reach the simulator. The other predictions let us compare the model’s responses without moving the robot.

## Hold a frame fixed

1. Run the frozen SmolVLA checkpoint in LeRobot 0.7.1's native synchronous LIBERO evaluator. Use task 0 of Spatial, Object, Goal and LIBERO-10. Choose initial-state rows 4 and 5 in each task. These eight starts are separate from the earlier experiment's rows 0–3. A one-frame compatibility check uses Spatial row 6 and is excluded.
2. Collect up to 61 controls per start at a simulated 20 Hz. Keep the first 10 of each 50-action prediction. Before controls 0, 30 and 60, copy the current pair of 256 × 256 RGB frames, eight state values and task description. The first prediction at each of these ticks uses fresh random noise.
3. Reset the policy queue and processors before every comparison. Use the same state, checkpoint, 10 denoising steps and CUDA noise tensor values. Recreate that tensor from a per-tick seed and verify the byte digest. Only the noise controls change the seed.
4. Repeat the original inference and compare all 350 output values with the original prediction. Recover the seven command components with the checkpoint postprocessor and check them against every overlapping control sent to the simulator.

| Comparison | What changes |
|---|---|
| Exact replay | Nothing. Any difference invalidates the frame. |
| Empty text | Supply an empty string. The checkpoint processor retains a newline token. |
| Other instruction | Rotate prompts from Spatial → Object → Goal → LIBERO-10 → Spatial. This also changes token length and may describe an impossible goal. |
| Black front, wrist or both | Set all RGB values of the indicated views to zero before preprocessing. Camera slots and the state stay present. |
| Resample only | Keep the entire observation and add 1, 2 or 3 million to the original seed. These three draws measure sampling variability on one frame. |

The primary measure is the mean absolute difference (MAE) of 10 × 7 postprocessed values before clipping. It combines command scales and has no interpretation in metres. We also show the arm's first six components separately. The gripper flip rate counts switches between positive and nonpositive values in component seven. A command crossing zero does not establish physical contact.

The first command, command 10 alone, the first 10 and the complete 50 are separate windows. The baseline normally discards 11–50. At tick 60 only the first command was sent before the recording cut off. For each window, average the three noise comparisons within each frame, then average frames within each start and give each start equal weight. Repeated observations and draws do not increase the number of starts.

The design was frozen before inference. Its canonical JSON SHA-256 is `78d94918680f9d196fb193750b589a91cc0cebc1a6b90a9f2d004207cb6d3a73`.

## What the GPU run showed

On 24 December 2026 one NVIDIA A800 processed 488 baseline controls with 56 fresh generations and 216 additional probes on 24 frames. The probes include 24 exact repeats and 72 noise-only calls. All 24 repeats matched all 50 original actions. All 48 saved RGB images matched the original simulator pixel digests. Peak PyTorch memory reserved was 1.246 GiB.

| Comparison | First MAE | 10th MAE | First 10 MAE | All 50 MAE | First 10 arm MAE | Gripper flips in first 10 |
|---|---:|---:|---:|---:|---:|---:|
| Exact replay | 0 | 0 | 0 | 0 | 0 | 0/240 |
| Empty text | 0.0826 | 0.0858 | 0.0800 | 0.0945 | 0.0696 | 9/240 (3.75%) |
| Other instruction | 0.0777 | 0.0906 | 0.0872 | 0.1140 | 0.0825 | 12/240 (5.00%) |
| Black front | 0.0496 | 0.0914 | 0.0716 | 0.0745 | 0.0570 | 17/240 (7.08%) |
| Black wrist | 0.2035 | 0.1883 | 0.2038 | 0.1980 | 0.1142 | 89/240 (37.08%) |
| Both black | 0.1404 | 0.2099 | 0.1860 | 0.2310 | 0.1188 | 68/240 (28.33%) |
| Resample only ×3 | 0.0199 | 0.0118 | 0.0143 | 0.0119 | 0.0157 | 0/720 (0%) |

**The answer depends on which command you read.** Blacking out the wrist changed the first ten commands most on the seven-component scale. The gripper accounted for 52% of that absolute difference. On the six arm components alone, blacking out both views changed more. The ordering also reverses when all 50 commands are included. Removing a second view need not increase a nonlinear policy's output difference.

For every captured frame, each text and camera change had a larger first-ten MAE than the average of the three noise-only draws on that frame. This descriptive comparison uses only eight starts and a limited set of prompts. Black images can be unfamiliar inputs. The experiment cannot establish a camera's general value, language understanding or a change in the probability of success.

## Try one prediction

Open the generated `index.html` locally. Choose Spatial row 4, tick 30, black wrist and component 7. Move the slider from step 1 to step 10. The sign differs on the first step and matches at step 10, yet seven of the first ten commands switch sign. Show the original image to inspect the view that was withheld. The plotted predictions stay fixed.

The viewer accepts `?lang=en&case=libero_spatial-0-r4&t=30&v=wrist_black&axis=7&step=10` and `?lang=zh`. It runs without a server. All 24 frames, both cameras and the nine measured predictions per frame are included. The three noise draws are selectable individually.

## Reproduce from local files

Use either environment preparation path in the [execution-length guide](vla-study.md). The input archive unpacks into `smolvla-inputs`. Run the commands from that directory or the project root. The input experiment needs only the pinned files and trusted environment, so the longer closed-loop study can be skipped. Use CPython 3.12 for the GPU run. The launcher checks that one selected GPU has at least 7 GiB free and limits PyTorch allocations to 3 GiB. CUDA context memory is separate. Mesa software EGL renders the images.

Set `EMBODIED_DATA` and `VLA_HOME` during preparation. Set `GPU_UUID` to one authorized NVIDIA GPU UUID. Use a new output directory on each run. Only `smoke` and `run` need CUDA. The audit, reports and tests use Python 3.10+ with the standard library.

```bash
export VLA_INPUTS_HOME="$EMBODIED_DATA/lab-platform/phase4/vla-inputs"
export CUDA_VISIBLE_DEVICES="${GPU_UUID:?Choose one GPU-UUID}"
python3 -B -S -m easyembodied.vla_inputs plan
python3 -B -S -m unittest easyembodied.tests.test_vla_inputs -v
bash easyembodied/vla_inputs/run.sh smoke "$VLA_INPUTS_HOME/smoke"
python3 -B -S -m easyembodied.vla_inputs audit "$VLA_INPUTS_HOME/smoke"
bash easyembodied/vla_inputs/run.sh run "$VLA_INPUTS_HOME/panel"
python3 -B -S -m easyembodied.vla_inputs audit "$VLA_INPUTS_HOME/panel" --reports "$VLA_INPUTS_HOME"
python3 -B -S -m easyembodied.vla_inputs.report "$VLA_INPUTS_HOME/source.zip"
```

The audit validates the frozen design, native prefixes, pipeline outputs, camera masks, text signatures, seeds, noise digests, queue replay and file digests. It reports changed runner files and skips table generation for a smoke run or changed sources. Saved hashes catch inconsistencies but do not independently authenticate the run. The input panel's combined record digest is `86d4dc534abf2167103c9a6b671349f44b4a9fb79831f142f6172d79b2482a4b`. Timing is included, so expect a new digest on another run.

- `summary.json` holds frame-level, start-level and overall scores, including each action component.
- `metrics.csv` has one row per frame, condition group and window. The three noise draws share a row.
- `card.json` supplies the bilingual tables. `index.html` embeds simulator images and measured predictions for local use.
- `source.zip` contains the two standalone experiments, tests, docs and license files. It excludes weights, images, traces, reports, datasets and installed software.

Original software by ZZH uses the [MIT license](../LICENSE). This guide credits [EasyEmbodied Lab](https://github.com/NeoZ-Lab/EasyEmbodied-Lab) by ZZH under [CC BY 4.0](CC-BY-4.0.txt). External models, data, assets and packages retain their upstream terms.
