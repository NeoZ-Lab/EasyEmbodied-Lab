# Panda · Can video predict when to rescan a cup?

**Author ZZH** · [简体中文](jepa-study.zh-CN.md) · [Code](../easyembodied/jepa_study/) · [Launcher](../tools/jepa_study.sh)

Panda measured the cup, but the tray may have moved since then. An overhead camera supplies four RGB images. The last arrives **480 ms** before the arm has to decide whether to measure again. Can those images warn the arm that trusting its old measurement might cause the task to fail?

We keep the V-JEPA 2.1 encoder fixed and train a small predictor on the features it produces.

On the same 384 MuJoCo cases, the arm finished **362** tasks with four frames, **327** with four copies of the last frame and **374** with a simple predictor that used pixels directly. The earlier images helped. The main comparison found no clear advantage over pixels.

You can run the study on its own. It needs no scheduler, language model, recorded votes or State-JEPA monitor.

## Try a case

Open `index.html` in a completed evidence directory. Choose **Reuse position** or **Scan again** before revealing either outcome. Switch to **Last frame × 4**, **Reversed** or **Later window** to inspect the precise images used. **Highlight changes** only alters the display. The buttons below the predictions find a missed failure, unnecessary scan, unchanged choice or win by either model. Pick a different force to hold the starting layout fixed.

The self-contained page replays all 384 recorded cases, including errors. It makes no network calls and runs no simulator or encoder. Add `?lang=zh` or switch languages in the header. Case order is shuffled independently of outcomes. Each case stores seven distinct capture times shared across the views.

## Verify or reproduce

For an existing run, use Python 3.12 with NumPy 2.2.6 from the source root. Set `run` to the absolute path containing `summary.json`. Verification is CPU-only and needs no model or robot assets.

```bash
python -B -m easyembodied.jepa_study --out "$run" verify
python -B -m easyembodied.jepa_study.page --out "$run" --verify
```

For a fresh run, set `EMBODIED_DATA` to an absolute data-volume path. Use a trusted, local [V-JEPA checkout](https://github.com/facebookresearch/vjepa2/tree/204698b45b3712590f06245fbfba32d3be539812) at the linked revision and your own ViT-g/384 target encoder. No downloads, API or environment changes occur in the launcher. Setup inputs are separate.

| Input | Reference installation under `$EMBODIED_DATA` | Override |
|---|---|---|
| Simulator | `playground/venv/bin/python` with [MuJoCo 3.3.7 and NumPy 2.2.6](../panda_lab/requirements.txt) | `JEPA_SIM_PYTHON` |
| GPU packages | `inference-venv/bin/python` with PyTorch 2.9.1+cu128, torchvision 0.24.1+cu128, NumPy 1.26.4, Pillow 12.3.0, timm 1.0.22, einops 0.8.1, safetensors 0.8.0 | `JEPA_GPU_PYTHON` |
| Encoder Python source | `deps/vjepa2`, imported in the GPU process | `JEPA_SOURCE` |
| Weights | `models/vjepa2_1_vitg_384.safetensors` | `JEPA_CHECKPOINT` |
| Panda assets | `playground/deps/menagerie/panda` with the [pinned file manifest](../panda_lab/data/menagerie.json) | Set `EMBODIED_DATA` before importing assets |

If needed, import a local [Panda model](https://github.com/google-deepmind/mujoco_menagerie/tree/fb36886b3023db08c198264e1e9956ab202c3e3b/franka_emika_panda) with the code below. The source directory contains `panda.xml`, `LICENSE` and `assets/`. If only the trusted original [ViT-g/384 checkpoint](https://dl.fbaipublicfiles.com/vjepa2/vjepa2_1_vitg_384.pt) is available, the second command extracts `target_encoder` locally. The measured run used an existing verified safetensors file. The optional converter was tested on a synthetic checkpoint. It rejects any output differing from the pinned SHA-256 in [design.py](../easyembodied/jepa_study/design.py).

```bash
sim="${JEPA_SIM_PYTHON:-$EMBODIED_DATA/playground/venv/bin/python}"
gpu="${JEPA_GPU_PYTHON:-$EMBODIED_DATA/inference-venv/bin/python}"
"$sim" -B -c 'from pathlib import Path; import sys; from panda_lab.assets import install; install(Path(sys.argv[1]))' "$PANDA_DIR"
CUDA_VISIBLE_DEVICES='' "$gpu" -B -m easyembodied.jepa_study.convert "$LOCAL_PT" \
    "$EMBODIED_DATA/models/vjepa2_1_vitg_384.safetensors"
```

Select one available BF16 CUDA device with at least 8 GiB free. The PyTorch allocator is capped at 7 GiB. The launcher defaults to four CPU workers. The measured run used eight. Choose a fresh output directory. Existing evidence is never overwritten.

```bash
export CUDA_VISIBLE_DEVICES="$GPU_UUID"
export JEPA_WORKERS=8
run="$(mktemp -d "$EMBODIED_DATA/cup-video.XXXXXXXX")/run"
bash tools/jepa_study.sh run "$run"
bash tools/jepa_study.sh verify "$run"
"$sim" -B -m unittest -v easyembodied.tests.test_jepa_study
```

## What the experiment measures

The [collector](../easyembodied/jepa_study/collect.py) runs the [native Panda world](../playground/arm.py) at 25 Hz. A fixed, synthetic pinhole camera casts rays at scene geometry, excluding the robot and hidden contact hull. It captures 144 × 144 RGB images. White rim, green cup and tray edges are visible. This extra sensor is distinct from the wrist scan. Depth uses a separate calibrated segmentation camera. The probes receive no case IDs, force, true cup pose or future outcomes.

| Split | Reset seeds inclusive | Force magnitudes in N | Cases |
|---|---|---|---:|
| Train | 7010–7089 | 0, .55, .64, .70, .75, .86, 1.06 | 560 |
| Validation | 7100–7123 | Same seven | 168 |
| Test | 7200–7247 | 0, .58, .665, .69, .72, .78, .94, 1.06 | 384 |

Two pilot layouts (7000–7001) are excluded. All force variants remain together. The local protocol records split membership, camera, input times, selection rule and primary contrast. We checked that no reset state or exact early clip crossed splits. The 1,112 paired starts produced 2,224 physical continuations. The test collection has no labels. After saving every predicted score and action, the collector reconstructs each prefix, checks exact sensor and state hashes, then runs both [branches](../panda_lab/experiment.py) from tick 72.

The primary target is failure of `reuse` on the **whole task**, including cup placement, door closure and retreat. At scores ≥ 0.5, choose `inspect`. Later retries follow the same controller. Brier is mean squared error against the measured failure indicator. Lower is better. A forecast can be wrong while the selected branch still succeeds.

- **Video** uses ticks 51, 54, 57 and 60. The [frozen target encoder](../easyembodied/jepa_study/encoder.py) receives four bicubic 384 × 384 frames with ImageNet channel normalization. Each of two temporal bins has 576 tokens of width 1,408. Spatial averages give 2,816 features. The adapter preserves BF16 after rotary position encoding.
- **Last × 4** repeats tick 60 and refits the head. **Reversed** passes 60, 57, 54, 51 through the original early head. **Late** refits on 51, 58, 65, 72 with no time left before the choice.
- **Pixels** averages 8 × 8 blocks of the same four early RGB images, yielding 3,888 features. **Motion** averages absolute RGB changes across the three adjacent pairs and the endpoints. **Depth** uses the displacement of the visible cup surface centroid in millimetres.
- The [GPU ridge probes](../easyembodied/jepa_study/probe.py) use training means and scale the mean squared row norm to one. Fit with an unpenalized intercept, clip scores to [0, 1], and choose the least validation Brier per view over seven penalties from 0.0001 to 100. Ties favor more regularization. No test threshold fitting.

## Held-out results

| Method | Brier ↓ | Correct forecasts | Successful tasks | Rescans | Rescued failures |
|---|---:|---:|---:|---:|---:|
| Video | 0.07125 | 347 | 362 | 184 | 169 |
| Pixels | 0.06641 | 359 | 374 | 196 | 181 |
| Motion | 0.08091 | 350 | 360 | 177 | 167 |
| Depth | 0.23875 | 242 | 287 | 139 | 94 |
| Training failure rate | 0.25782 | 193 | 193 | 0 | 0 |
| Last × 4 | 0.16895 | 305 | 327 | 156 | 134 |
| Reversed | 0.23345 | 259 | 327 | 202 | 134 |
| Late | 0.04582 | 370 | 380 | 197 | 187 |
| Always reuse | — | — | 193 | 0 | 0 |
| Always inspect | — | — | 384 | 384 | 191 |

**Primary contrast** was video minus pixels in Brier, +0.00484 with a paired 95% interval of [−0.00422, +0.01466]. We drew 4,000 bootstrap samples of whole layouts, holding the fitted probes fixed. The remaining comparisons are descriptive. Video and pixels made the same choice in 342 cases. Among the 42 changes, video gained eight successful tasks, lost 20 and tied on 14. Its success difference was −3.13 percentage points [−5.73, −0.52].

All 42 choice changes occurred among 288 cases at six unseen forces. Video completed 266 of these, pixels 278. At 0.78 N on layout 7200, video predicted 0.27325 and kept the old measurement. The task failed at 5.44 s. Pixels scored 0.51822 and the rescan led to success at 17.44 s. On layout 7202 at 0.94 N, video scored 0.55894 and rescued the task while pixels scored 0.47734 and missed it. Force magnitude alone is misleading. Reuse succeeded 0/48 times at 0.94 N and 34/48 times at 1.06 N.

Video beat repeated last frames by 0.09770 Brier units [0.08414, 0.11123]. Reversal also hurt, but it changes the input distribution. The study shows sensitivity to the clip in a single synthetic scene. It does not establish physical reasoning, generalization to real cameras, or benefits over automatic rescanning. The tray itself can reveal motion. Every rescan succeeded here, so harm estimation remains untested.

## Evidence and portability

One A800 encoded 3,720 clips with a frozen 1,013,267,968-parameter network in batches of eight. Peak PyTorch allocation was 2,424 MiB and peak reservation 2,854 MiB. The first single-clip call took 519 ms. Twenty warm calls had median 122.9 ms and p95 127.3 ms, including resize, transfer and pooling. These are shared-device wall times, excluding rendering, model load, head selection and robot control. No deadline was enforced. Only supervised linear probes were trained.

`protocol.json`, `freeze.json`, `predictions.json` and `outcomes.json` record the ordered stages. `summary.json` includes per-force results. `card.json` supplies bilingual tables. [CPU verification](../easyembodied/jepa_study/audit.py) checks sensor alignment, recomputes controls, all 42 ridge candidates, scores, actions and aggregate statistics from saved data. It does not rerun the GPU backbone or physics, or provide an external timestamp.

The following commands package the source and the audited run separately. The source archive uses an explicit file list. The evidence archive contains local simulated observations, embeddings, fitted heads and the offline page. Both omit third-party checkpoints, meshes and environments. Review applicable asset and model terms before redistribution.

```bash
work="$(mktemp -d "$EMBODIED_DATA/cup-archives.XXXXXXXX")"
python -B -m easyembodied.jepa_study.bundle "$work/jepa-study-source.zip"
"$sim" -B -m easyembodied.jepa_study.bundle "$work/jepa-study-evidence.zip" --evidence "$run"
```
