# EasyEmbodied Lab · Run SmolVLA on LIBERO

**Author ZZH** · [简体中文](lerobot-libero.zh-CN.md) · [Home](../README.md) · [Results](results.md) · [Legacy forks](libero.md)

First give SmolVLA a frame from a demonstration. You get a prediction, but the picture stays the same. Now let the model control the arm in LIBERO using the [LeRobot evaluator](https://huggingface.co/docs/lerobot/en/libero). This time the simulated arm executes each command, changing what the cameras see next.

Both steps run on CPU. If you’d like to start before installing anything, try [the recorded exercise](experiments.md).

## 1. Prepare an isolated environment

Use Linux x86-64, Bash, [uv](https://docs.astral.sh/uv/) and Python 3.12. The renderer needs Mesa software EGL and the DRI drivers. Installation and the first download require access to package indexes, the PyTorch wheel server and Hugging Face. You don’t need a login, API key, Studio archive or GPU.

Run the commands from the project root in the same shell. The first line creates a temporary directory. To keep your work, set the variable to an absolute path on your data drive instead.

```bash
export EMBODIED_DATA="$(mktemp -d)"
tools/research.sh setup
tools/research.sh prepare --fetch
tools/research.sh prepare
runs=$(mktemp -d "$EMBODIED_DATA/lab-platform/research.XXXXXXXX")
tools/research.sh libero --out "$runs/first"
python3 -B -S tools/check_libero.py "$runs/first"
```

The launcher uses `$EMBODIED_DATA/lab-platform` for its environment, private HOME, Hub snapshots, cache and LIBERO configuration. It leaves the original `./lab` and `./studio` environments alone. To reuse an unmodified copy of the assets, replace the first fetch with `tools/research.sh prepare --fetch --assets /absolute/path/to/libero/assets`. Keep that tree available. Use a fresh root to change it. The download contains a model file of 906,712,520 bytes. Allow several GB for the environment, caches and data. The launcher never uploads results.

- [The CPU lock](../easyembodied/requirements-libero-cpu.txt) pins LeRobot 0.7.1, hf-libero 0.1.6, robosuite 1.4.0, Gymnasium 1.4.0, MuJoCo 3.3.7 and PyTorch 2.12.1+cpu. A PyTorch 2.9.1 trial passed the package resolver but failed on a compiler option imported by the runtime. Installing the tested versions resolved the import without patching upstream code.
- [The snapshot manifest](../easyembodied/libero_pins.json) checks SHA-256 for 7 dataset files, 10 processor files, 6 policy files and the 585-file asset tree. Only `prepare --fetch` allows model and data downloads. `prepare` verifies local files. The run checks them again and works offline. The tested setup used verified local wheels and a matching local asset tree. A single uninterrupted installation over a public network has not been timed or validated here.
- If EGL has no software device, install the Mesa drivers. `MUJOCO_GL=osmesa tools/research.sh libero` is an alternative for machines with OSMesa. That renderer was not part of these measurements. Recheck observations when changing hardware, renderer or library versions.

### A local installation when downloads are unreliable

The public PyTorch server timed out during setup on this host. We rebuilt the environment offline with **124 wheels** and repeated the first 79-step rollout and the [four-task check](results.md). Every recorded observation and command matched. That check used the local Hub snapshots and LIBERO assets. The weights and wheels stay outside the repository.

Use a trusted wheel directory on the same Linux x86-64 and Python 3.12 target. Install `uv`, Python 3.12 and the renderer first. One way to prepare a wheel directory on a connected machine is `pip wheel`. Some packages build from source and need a suitable build environment. Set `WHEELS` to an absolute path outside the checkout. Use an empty directory for the build and verify the checksum list from a trusted source after transfer.

```bash
# On the connected machine
python3.12 -m pip wheel -r easyembodied/requirements-libero-cpu.txt --wheel-dir "$WHEELS"
(cd "$WHEELS" && sha256sum ./*.whl > SHA256SUMS)

# On the target after transferring trusted files
(cd "$WHEELS" && sha256sum --check SHA256SUMS)
tools/research.sh setup --wheelhouse "$WHEELS"
tools/research.sh prepare --assets "$LIBERO_ASSETS"
tools/research.sh prepare
```

Before the first offline `prepare`, copy the dataset, processor and model repositories from a previously verified `$EMBODIED_DATA/lab-platform/cache/huggingface/hub` to the same relative location under the new root. Retain both blobs and relative symlinks. Set `LIBERO_ASSETS` to the absolute path of the unmodified assets directory. Do not transfer account credentials. Check the [upstream terms](ecosystem.md) before sharing any third-party files. Continue with the `runs=` line above. If the network is available for the Hub only, use `prepare --fetch` instead. The local setup disables package downloads and separately checks the CPU package hashes in the lock. The remaining wheels depend on your trusted source.

## 2. Check the data flow

Open the printed `index.html` locally or [use SSH](experiments.md). The report is a saved trace. Use its research view for the dataset example, camera previews, state, normalized output, action sent to the environment, queue status and elapsed time.

| Boundary | What happens |
|---|---|
| [Dataset](https://huggingface.co/datasets/lerobot/libero/tree/a1aaacb7f6cd6ee5fb43120f673cebb0cfea7dd4) | Native `LeRobotDataset` opens episode 0, 214 frames at 10 Hz, from a corpus with 1,693 episodes in its metadata. PyAV decodes two cameras. The white-mug instruction belongs to this recording. The example predicts frame 0 and prints its reference in the report. The policy never receives the reference action. |
| [Policy](https://huggingface.co/lerobot/smolvla_libero/tree/1611e7bf8e0769ca05e39c7604fdee32a96dd82d) | Build the model with the pinned [SmolVLM2 configuration and tokenizer](https://huggingface.co/HuggingFaceTB/SmolVLM2-500M-Video-Instruct/tree/4cde9d208e19519c36917aa170fffc7e381aa0ad). Strictly load the complete fine-tuned state including the visual language backbone, 450,046,176 parameters. `load_vlm_weights=False` skips a redundant base checkpoint. |
| [Simulation](../easyembodied/smolvla.py) | Reseed after the dataset example. Native `eval_policy` resets the policy for each episode. The first Spatial task asks for a black bowl on a plate. Input consists of the task text, two 256 × 256 RGB frames and eight state values covering end-effector position, axis-angle orientation and both gripper joints. LeRobot handles camera orientation, checkpoint key mapping and normalization. |
| Execution | Generate a 50-step chunk with ten denoising steps and use its first ten commands before the next inference. Each seven-value relative command passes through the checkpoint postprocessor to the simulation at 20 Hz. The record captures the array at `env.step`. Internal motor saturation and joint motion are distinct from this command. |
| Evidence | A passive Gymnasium wrapper records T commands with T + 1 observations, including the terminal frame. Full-resolution image hashes and smaller 144 px JPEG previews serve different purposes. The final frame has no policy action. Source `queue` means reuse within the current model chunk. |

## 3. Reproduce the same start

```bash
tools/research.sh "$runs/first/config.json" --out "$runs/again"
python3 -B -S tools/check_libero.py "$runs/first" --repeat "$runs/again"
```

[The audit](../tools/check_libero.py) runs without ML packages. It checks the paired fingerprint, pinned revisions, clock, queue boundaries, successes, native rewards, horizon, actions and endpoint. With the same `EMBODIED_DATA` it checks the official normalization statistics too. `stats: skipped` means the transform could not be checked. Supply `--stats /path/to/meta/stats.json` if necessary. A repeat compares every stored observation and command, ignoring timing. A trace audit alone cannot rerun physics or reconstruct full camera pixels from previews.

Use outputs from two separate executions. The checker rejects the same file, byte copies and records identical even in timing. It checks the schema, the runner source manifest, ten key versions against the CPU lock, explicit reset indices, renderer, task consistency within a group and the evaluator's Wilson interval. `changed_runner_files` lists source differences between two traces even when the measurements match. A matching trace cannot prove that files were produced independently. Treat these hashes as consistency checks.

`outside_unit_box` counts steps where any component of the seven-value command at `env.step` exceeds the declared [−1, 1] bounds. `outside_by_axis` counts each component separately. One command can exceed several bounds. The audit leaves commands unchanged. The Research view shows the original value and can jump to the next out-of-range arm command. Compare subsequent state before inferring physical motion.

The native reset index and random seed play different roles. In one synchronous environment the fixed state table starts at 0 and advances once per episode. The environment settles for ten unscored no-op controls. LeRobot supplies environment seeds 42, 43 and so on. The policy clears its action queue for each episode. Torch sampling advances from a single seed across the evaluation sequence. Reproduce later episodes by repeating the original sequence. Changing the seed alone does not select another fixed start.

## 4. Reproduce the four-task check

Use the same shell as above and a fresh output directory for each run. Keep `max_steps` null for a full native horizon.

```bash
python3 -B -S - "$runs" <<'PY'
from easyembodied.config import read_config
from pathlib import Path
import json, sys
for suite in ("libero_spatial", "libero_object", "libero_goal", "libero_10"):
    cfg = read_config("libero")
    cfg["parameters"].update(suite=suite, task_id=0, episodes=5, max_steps=None)
    with (Path(sys.argv[1]) / (suite + ".json")).open("x") as f:
        json.dump(cfg, f, indent=2)
PY
for suite in libero_spatial libero_object libero_goal libero_10
do
    tools/research.sh "$runs/$suite.json" --out "$runs/$suite"
    python3 -B -S tools/check_libero.py "$runs/$suite"
done
```

For a short plumbing check, copy [the preset](../examples/libero.json) and set `max_steps` to 12. Use `--allow-short` with the audit. A capped run can end before a goal becomes reachable. Keep it separate from [the four-task results](results.md). Changing `dataset_frame` changes only the recorded example. Change `suite` and `task_id` for the simulated task.

Only this CPU SmolVLA checkpoint is wired into the native comparison. For a new model, use [LeRobot's policy extension mechanism](https://huggingface.co/docs/lerobot/en/bring_your_own_policies), verify its camera names and action convention, and repeat the same start check. [The older research launcher](libero.md) remains available for π₀.₅-JEPA forks and recorded recovery studies. Their reset and scoring protocols differ.
