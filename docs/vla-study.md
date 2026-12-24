# SmolVLA on LIBERO · How long should the robot keep a plan?

**Author ZZH** · [简体中文](vla-study.zh-CN.md) · [Design](../easyembodied/vla_study/protocol.py) · [CUDA runner](../easyembodied/vla_study/runner.py) · [Offline audit](../easyembodied/vla_study/audit.py)

A vision-language-action policy sees two images, the robot state and an instruction. It proposes 50 commands at a time. **Which would you expect to work better, executing 5, 10 or 25 before looking again?** A shorter interval should cost more inference time per control. The prediction for task success was deliberately open.

This is a separate, simulation-only experiment with a fixed checkpoint. It runs independently of the scheduling and recovery experiments. There is no training or live robot connection.

## Match starts before comparing outcomes

Run these commands from the source root with Python 3.10 or newer. They need no ML packages, model files or GPU. The tests use synthetic inputs.

```bash
python3 -B -S -m easyembodied.vla_study plan
python3 -B -S -m unittest easyembodied.tests.test_vla_study -v
```

| Held fixed | What changes |
|---|---|
| The same [SmolVLA checkpoint](https://huggingface.co/lerobot/smolvla_libero/tree/1611e7bf8e0769ca05e39c7604fdee32a96dd82d), 450,046,176 parameters, 10 denoising steps and 50 proposed actions | LeRobot's native action queue consumes the first *k* commands. The checkpoint default is 10. We also try 5 and 25. |
| 20 Hz relative control, task 0 in each of Spatial, Object, Goal and LIBERO-10, hard resets and ten unscored settling controls | Fixed state rows 0, 1 and 2 in each task give **12 matched starts**. The three conditions rotate through the three execution positions in each task. |
| Each decision gets the current instruction, two 256 × 256 RGB images and eight state values. Camera orientation, key mapping and normalization use native processors. | The next inference reads fresh observations after 0.25, 0.5 or 1.25 seconds of **simulated** time. Observations are recorded every step. |
| The table row and environment seed match across conditions. A dedicated CUDA generator draws float32 Gaussian noise from a seed indexed by task, start and zero-based control tick. | Two inferences on the same tick use the same noise. Extra inferences also draw fresh samples. The comparison measures the whole execution rule and cannot isolate the effect of vision from resampling. |

The main outcome is native LeRobot success within 280, 280, 300 and 520 commands respectively. A timeout is a failure. Report wins and losses against *k* = 10 at the same start. Compare completion steps only where both runs succeed. The sample covers four chosen tasks. Related starts within one task do not establish performance across all of LIBERO.

A 12-step warm-up uses Spatial row 3. A separate repeat at the end reuses Spatial row 0 with *k* = 10 in the same process. Both are excluded from the 36 scored episodes. The full design was fixed before the first rollout. Its canonical JSON SHA-256 is `dd84619653a13b0c845523689e8b57249f6a1e38bba9e4934a3d791a87b4332a`.

## Measured result on 24 December 2026

**All three settings succeeded at 8 of 12 starts.** Executing 25 commands used 113 inferences versus 268 at the default interval. It gained one success and lost another. Executing five commands used 539 inferences and preserved every success and failure of the reference. Both alternatives changed sent commands at all 12 starts.

| Commands per plan | Success | Control steps | Inferences | Median ms per fresh plan | Mean ms per control | Steps outside [−1, 1] |
|---:|---:|---:|---:|---:|---:|---:|
| 5 | 8/12 | 2,681 | 539 | 434.56 | 84.52 | 2,044 |
| 10 | 8/12 | 2,640 | 268 | 423.18 | 41.30 | 1,783 |
| 25 | 8/12 | 2,673 | 113 | 348.77 | 17.91 | 2,010 |

All **920** fresh inferences exceeded 50 ms on this shared GPU. The mean over **7,994** controls includes queue reads. Differences in fresh plan latency may reflect changing contention. Algorithmic work per generation stayed fixed. Among out-of-range commands the gripper component exceeded the declared bounds on 2,043, 1,783 and 2,008 steps respectively. Some steps had more than one component outside the bounds.

| Task | 5 | 10 | 25 |
|---|---:|---:|---:|
| Spatial · bowl | 2/3 | 2/3 | 2/3 |
| Object · soup | 2/3 | 2/3 | 3/3 |
| Goal · drawer | 3/3 | 3/3 | 2/3 |
| LIBERO-10 · two items | 1/3 | 1/3 | 1/3 |

As an exploratory sensitivity check, removing one whole task at a time moves the success difference for 25 versus 10 from −1/9 to +1/9 depending on the omitted task. The difference for 5 versus 10 stays zero. These are descriptive comparisons of the measured starts.

The 77-step repeat matched all stored non-timing fields in the trace, including both terminal image hashes. The maximum inverse-transform error was below 2.23 × 10⁻⁷. Peak PyTorch reserved memory was 1.25 GiB. These counts exclude the warm-up and repeat. The canonical episode manifest digest in `summary.json` is `1e9c739c8316ebb812b1947ba205a72b069516f45a4a30b7dc15578e3c54ab5e`. It includes timing and will differ on a rerun.

## Two matched starts tell different stories

Compare 25 commands with the default 10. In both examples the first ten sent commands and the first eleven observations match exactly. At tick 10 the default policy generates a new plan while the 25-step queue continues. The next observation first differs at tick 11.

| Task and reset | Outcome at 10 | Outcome at 25 | Tool separation at tick 11 | Largest separation over the common time span |
|---|---|---|---|---|
| Object 0 · row 0, soup to basket | Timeout at 280 | Success at 138 | 0.274 mm | 20.76 mm at tick 130 |
| Goal 0 · row 1, open middle drawer | Success at 124 | Timeout at 300 | 0.272 mm | 107.76 mm at tick 124 |

In the soup task, the X command at tick 10 was 0.246077 with a fresh plan and 0.194215 from the queue. The robot was still at the same position when the commands were sent. Select **Next split outcome** to inspect the opposite result on the drawer. The position gaps are exploratory Euclidean distances between measured tool positions at equal ticks. They do not identify the cause of a failed grasp or drawer opening.

## Reproduce offline

The tested machine used Linux x86-64, CPython 3.12.3, an NVIDIA A800 80GB PCIe, PyTorch 2.9.1+cu128, torchvision 0.24.1+cu128, LeRobot 0.7.1, hf-libero 0.1.6, robosuite 1.4.0 and MuJoCo 3.3.7. Rendering uses Mesa software EGL, independent of the selected CUDA inference device. The launcher requires one full NVIDIA GPU UUID, at least 12 GiB free before launch and a fresh output path. The PyTorch allocator is capped at 10 GiB. Other GPU allocations such as the CUDA context are separate.

Choose **one** preparation path. Use trusted local environments and snapshots. The [input manifest](../easyembodied/libero_pins.json) pins the model, tokenizer and processor files, LIBERO statistics and 585 assets. The study reads no demonstration videos. The launcher keeps writable state under `VLA_HOME`, defaults to offline mode and does not upload anything. Keep the linked source trees available.

### A. Existing LeRobot research setup

Use an already prepared EasyEmbodied Lab research tree and a separate trusted CUDA virtual environment, both for CPython 3.12. Replace the two directory values with your own absolute paths.

```bash
export EMBODIED_DATA=/path/to/prepared/data
export VLA_HOME="$EMBODIED_DATA/lab-platform/phase4/vla"
bash tools/vla_study.sh setup /path/to/cuda-venv
```

Setup creates a fresh environment. It links LeRobot and simulation packages from the existing CPU environment and the torch, torchvision, Triton and NVIDIA libraries from the CUDA environment. Package metadata is copied. Install no packages into this overlay. Use a new `VLA_HOME` to change dependencies.

### B. Standalone source bundle

Unpack the archive and enter `smolvla-study`. Use a fresh absolute data root and supply trusted local snapshots matching the manifest. Set `MODEL` and `PROCESSOR` to the two snapshot directories, `STATS` to the dataset's `meta/stats.json` and `ASSETS` to the LIBERO asset tree. Staging verifies their digests and creates local links. It works without the rest of EasyEmbodied Lab.

```bash
export EMBODIED_DATA=/path/to/new/data
export VLA_HOME="$EMBODIED_DATA/lab-platform/phase4/vla"
python3 -B -S -m easyembodied.vla_study.portable stage "$EMBODIED_DATA" \
  --model "$MODEL" --processor "$PROCESSOR" --stats "$STATS" --assets "$ASSETS"
mkdir -p "$VLA_HOME"
ln -s /path/to/trusted/combined-cuda-lerobot-venv "$VLA_HOME/runtime"
```

Use a combined environment matching the [140 recorded packages](../easyembodied/vla_study/requirements-cu128.txt). A fresh installation from these version pins would need trusted matching wheels, including both CUDA builds. This run reused installed packages. The version list does not authenticate wheel contents.

### Run and inspect

Set `GPU_UUID` to the full identifier of the GPU you are authorized to use. The script checks visibility and the CUDA runtime's device identity. A missing, ambiguous or mismatched device stops evaluation.

```bash
export CUDA_VISIBLE_DEVICES="${GPU_UUID:?Choose one GPU-UUID}"
bash tools/vla_study.sh smoke "$VLA_HOME/smoke"
python3 -B -S -m easyembodied.vla_study audit "$VLA_HOME/smoke"
bash tools/vla_study.sh run "$VLA_HOME/panel"
python3 -B -S -m easyembodied.vla_study audit "$VLA_HOME/panel" --reports "$VLA_HOME"
```

The short test exercises two inferences and ten queued commands under a 12-step cap. It cannot produce the full study report. Use a fresh directory for a repeat. To rebuild the report later, choose another empty report directory. To export only the source, tests, license notices, dependency list and guides, run `python3 -B -S -m easyembodied.vla_study.portable pack /path/to/new-source.zip`.

For a cross-process check, the following command independently audits both outputs and compares the matched warm-ups. Compare two complete runs by leaving out the last flag. The comparison checks all recorded sensors, predictions, commands, rewards and terminal flags, ignoring timing. A duplicate with identical timing is rejected.

```bash
python3 -B -S -m easyembodied.vla_study.portable compare "$VLA_HOME/panel" "$VLA_HOME/smoke" --warmup-only
```

**Compatibility.** The policy registry in LeRobot 0.7.1 imports an unrelated Praxis attention wrapper that asks PyTorch 2.9.1 for an unsupported compiler option. During registry import only, the runner returns that unused dynamic attention function without compilation. The original torch function is restored immediately. The installed packages remain unchanged. SmolVLA runs in eager mode with the checkpoint's mixed bfloat16 and float32 parameters. The runner strictly loads the fine-tuned weights, including the complete backbone. It selects the LIBERO reset table row through the synchronous adapter and checks that the index advances exactly once.

## Read the evidence

- Open `index.html` locally. Switch between English and Chinese, pick a start, switch *k* and use **First different command**. The dashed line is the alternative. A command at tick *t* precedes the position at *t* + 1. The final observation has no command. Plots use rounded measurements. The audit uses full precision.
- `summary.json` contains the paired outcomes, step counts, timing, out-of-bounds counts, task identities and repeat comparison. `pairs.csv` has one row per scored start, with total `select_ms` per condition. `card.json` contains bilingual tables. With `?lang=en&case=libero_object-0-r0&k=25&t=10` appended to the local page URL, the viewer opens the first Object start at tick 10.
- Each rollout records the normalized 50-step proposal at every generation, the selected action, the unnormalized command at `env.step`, two camera hashes and the eight-value state. A command outside the declared [−1, 1] range is retained. It does not by itself establish motor saturation or physical motion.
- The audit checks the design, manifest, statistics, episode hashes, reset table, common observation and command prefixes, noise at shared inference ticks, queued actions, inverse transforms, rewards and terminal flags. It reports runner source differences and compares the recorded key packages to the environment pins. Hashes can reveal inconsistencies. They cannot reconstruct pixels or authenticate an execution.
- Timing measures synchronized wall time around `select_action`, including noise generation and queue access. The per-step value divides the sum by all commands in that condition. It excludes processors, physics and rendering. GPU load was shared, and the synchronous simulator waits for inference. A low average cost per command does not demonstrate a 50 ms real-time deadline.

## Attribution

Original software by ZZH uses the [MIT license](../LICENSE). This guide credits [EasyEmbodied Lab](https://github.com/NeoZ-Lab/EasyEmbodied-Lab) by ZZH under [CC BY 4.0](CC-BY-4.0.txt). External packages, models, data and assets retain their upstream terms. The source archive excludes all model weights, environments, datasets, assets, traces and generated reports.
