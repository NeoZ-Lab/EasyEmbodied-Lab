# OpenPI checkpoints on the same LIBERO starts

Author ZZH · [简体中文](pi-study.zh-CN.md)

How soon does a change of policy show up in the arm’s motion? We ran π₀.₅ and π₀.₅-JEPA on two LIBERO Spatial tasks that involve picking up a bowl. We compared the first five commands and the final result. Then we repeated each start with the middle of the front camera image obscured for one simulated second.

Both policies use the same [worker](../libero_lab/worker.py), [controller](../libero_lab/policy.py) and [simulator](../libero_lab/sim.py). We ran without AMMA and turned off monitoring, the teacher model, fallback actions and resampling.

## Read the recorded comparison

| Policy | Clear | Masked | Total | GPU calls | Steps |
| --- | ---: | ---: | ---: | ---: | ---: |
| π₀.₅ | 5/6 | 5/6 | 10/12 | 311 | 1,532 |
| π₀.₅-JEPA | 6/6 | 6/6 | 12/12 | 267 | 1,317 |

The two differences both involve index 42. On T4 with a clear view the baseline reached 220 steps without success and the auxiliary release succeeded at step 123. On T5 with the front mask the corresponding results were failure and success at step 93. In the other ten pairs both succeeded. The baseline switched from failure to success with masking on T4 and from success to failure on T5. Equal aggregate scores would hide those changes.

The two policies sent different initial commands on all six starts. Median XYZ RMS difference was 0.0704. At mask onset the within-policy median XYZ differences were 0.1141 and 0.0666, and the visual cosine distances were 0.02641 and 0.02349. The auxiliary query distance was 0.000095. A small change in the pooled vector alone cannot establish accurate future prediction.

The A800 ran 578 requests. JAX allocator peaks were 6,591 and 6,605 MiB. After excluding the first request per process, median / p95 round trips were 198.6 / 203.4 ms and 221.9 / 312.3 ms. These include probe traffic, with more data returned by the auxiliary release. There was no real-time deadline. Before clipping, 2,214 of 21,770 and 1,759 of 18,690 predicted components exceeded unit magnitude, including unused parts of the plans. CPU replay checked 2,873 frames including reset frames.

## Check an evidence package on a CPU

Unzip the source and evidence archives into separate directories. From the source root, use Python 3.10+ with NumPy. The following command reads only the recorded evidence. Set `records` to the unpacked directory containing `summary.json`.

```bash
records=/absolute/path/to/records
EMBODIED_DATA="$records/raw" python -B -m easyembodied.pi_study.report offline
python -B -m unittest easyembodied.tests.test_pi_study
```

The first command runs [native trial checks](../libero_lab/audit.py), verifies the recorded evidence hashes and replay receipts, reconstructs the paired metrics and checks the bilingual cards. It trusts the recorded installation metadata. It runs neither the model nor a new simulation. A worker-grid test also needs Pillow. The standard-library subset runs with `-S`.

Use `summary.json` to look up each episode ID. The numeric evidence archive excludes videos and posters. Inspect `raw/episodes/<id>/trace.jsonl` for every submitted command and applied action, and `features.npz` in the same folder for predicted blocks and hidden features. The raw camera pairs immediately before inference at steps 0 and 20 are in `witness/<id>-<step>.npz`. Load arrays with `allow_pickle=False`. The file `card.json` contains English and Chinese workbench tables.

## Run fresh rollouts

Use a trusted, existing EasyEmbodied Lab installation. Keep the new output path short enough for a Unix socket under `raw/run` and outside the checkout. The launcher links the installed environments, assets and checkpoints into an isolated directory and uses local caches. It performs no download.

- The simulator uses Linux, Mesa software EGL, FFmpeg, [simulation packages](../libero_lab/requirements-sim.txt), native LIBERO revision `8f1084e3132a39270c3a13ebe37270a43ece2a01` and the original task 4 and 5 initial states. This run used Python 3.10, MuJoCo 3.2.3, robosuite 1.4.1 and NumPy 1.26.4.
- The GPU service needs the existing [inference environment](../inference/requirements.txt), the [pinned OpenPI readout](../inference/prepare.py) on revision `cdf8413f59af3e59fea8e899f90c3d6bc8f9125f`, the PaliGemma tokenizer and both [step-29999 checkpoint directories](../inference/weights.json). This run used Python 3.12, JAX 0.5.3 and Flax 0.10.2.
- Choose one physical GPU by UUID. The native batch-one A800 profile allows 8,192 MiB of JAX pool space, plus framework overhead and headroom. The models run in sequence. Both cameras render on the CPU.

```bash
export EMBODIED_DATA=/absolute/path/to/installed/data
out=/absolute/path/to/new-study
CUDA_VISIBLE_DEVICES=GPU-xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx tools/pi_study.sh run "$out"
tools/pi_study.sh replay "$out"
tools/pi_study.sh report "$out"
tools/pi_study.sh verify "$out"
```

The [launcher](../tools/pi_study.sh) accepts a fresh directory for a run. It records the design, input hashes and native code hashes before inference. The [replay stage](../easyembodied/pi_study/report.py) reapplies the actual commands in fresh software-rendered environments, verifies frame signatures and terminal conditions, and checks both camera pairs against lossless inputs. Repeated calls resume from receipts bound to the evidence. This step uses recorded actions without sampling new ones. The two reporting commands independently read all 45 checkpoint files, totaling about 24.9 GB, against the release manifest. Each also requires complete replay receipts, matching starts and all 24 trials.

To create the source and evidence packages separately, use fresh destinations outside the checkout. The second command requires NumPy and runs the offline checks. Neither package contains model weights or the linked installations.

```bash
python -B -m easyembodied.pi_study.bundle /absolute/path/to/pi-study-source.zip
python -B -m easyembodied.pi_study.bundle /absolute/path/to/pi-study-evidence.zip --evidence "$out"
```

## What is matched

The six starts use public reset indices 42–44 for each of two tasks. T4 moves a black bowl from the top drawer to the plate. T5 moves it from a ramekin to the plate. These are exploratory benchmark starts that may overlap training or earlier evaluations. A clear and a masked rollout reuse each start. Treat the shared starts as six groups.

Each reset settles with ten open-gripper steps, then allows up to 220 control steps at a simulated 20 Hz. The first successful native placement ends the trial. The [input adapter](../inference/pi05.py) receives two 256 × 256 RGB images, the task prompt and eight robot coordinates. It resizes to 224 × 224. The right wrist placeholder is masked. The adapter normalizes state, while this π₀.₅ configuration disables tokenized state and lacks the older continuous state token. Matching the state verifies the physical start.

For each task and seed, all four runs share initial RGB bytes, state, physical fingerprint and prompt. [Sampling keys](../libero_lab/control.py) depend on task, seed, noise index 2441 and the planning step. Both models draw the same-shaped noise with matching keys at every shared planning boundary. The sampler uses ten denoising steps and predicts ten seven-component commands. Components are clipped to [−1, 1]. The controller applies up to the first five and replans. The audit checks the delivered prefix through the final action. A different command can change later observations, so cross-model action differences are measured at reset.

At steps 20–39 the masked condition replaces pixels in rows and columns `[51, 204)` of the front image with RGB (80, 80, 80). Compare **within one checkpoint** at step 20. The preceding physical history, incoming action, wrist view, state and key must agree. Subsequent outcomes measure the entire closed loop. XYZ RMS is the square root of the mean squared difference over 15 normalized translation components in the five queued commands. It has no distance unit. A change counts any unequal component in the five clipped commands, including rotation and grip.

The visual readout concatenates the two mean image-token vectors into 4,096 values. The auxiliary checkpoint also pools its 64 query tokens into 2,048 values. We report cosine distances within each representation. The action suffix cannot attend to those query tokens. We measure query sensitivity only and do not score its future target. The two released checkpoints also differ in training configuration, including nominal batches of 256 and 128. The released auxiliary configuration disables geometric augmentation. The comparison cannot isolate a causal effect of JEPA.
