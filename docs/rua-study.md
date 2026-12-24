# EasyEmbodied Lab · Would Fast-RUA check the cup again?

**Author ZZH** · [简体中文](rua-study.zh-CN.md) · [Local worker](../easyembodied/rua_local.py) · [Panda setup](../panda_lab/requirements.txt)

Panda is about to lower its open gripper. The wrist camera took two photos earlier, and the arm still has the cup position it measured then. Is it worth looking again?

This [experiment](../easyembodied/rua_study/) shows one local model four versions of the information available at that moment. For each version, we ask twice with the options in opposite orders. Inspect the votes and see when the controller falls back to the old position. Then compare what happened when the arm tried both actions in simulation.

You don’t need a scheduler, a trained selector, a cloud service or an API key.

## Try the question first

In an exported lesson, choose an input and look at the image ages. Pick **Reuse** or **Rescan** to reveal the votes and both continuations. Switch the input while holding the snapshot fixed. Use **Next** to hide the answer again. The language button and `?lang=zh` or `?lang=en` work offline. This page replays saved evidence. It embeds the answers for inspection. Use it for teaching.

The command line also offers a short text version after collection. The first command prints only decision-time signals. The second requires completed votes.

```bash
python3 -B -S -m easyembodied.rua_study case --out "$study" --index 2
python3 -B -S -m easyembodied.rua_study case --out "$study" --index 2 --reveal
```

## Repeat the study

Use separate [CPU simulation](../panda_lab/requirements.txt) and [inference](../easyembodied/rua_study/requirements-inference.txt) environments, a trusted local Fast-RUA-4B-SFT checkpoint and one free BF16 device. Run from the checkout root. The worker checks for 19 GiB available and caps the PyTorch allocator at 16 GiB. Driver and context memory are additional. Weight SHA-256 is pinned to `9df2b14eab3608b60ad6dbdf07471ec4c2b64304561edd988aeeeb713123aab2`.

The source ZIP contains ZZH’s simulation-trained CPU state predictor and thresholds. Keep the Panda XML, 67 meshes, license and third-party model files outside the checkout. We used CPython 3.12.3 and [Fast-RUA-4B-SFT revision 80e4eac](https://huggingface.co/Haodong082399/Fast-RUA-4B-SFT/tree/80e4eac50d9a9a63e3c828af3ab6b6ec41c4d101). For an offline import, set `EMBODIED_DATA` to an external directory and `PANDA_DIR` to a local copy of [Menagerie’s Panda](https://github.com/google-deepmind/mujoco_menagerie/tree/fb36886b3023db08c198264e1e9956ab202c3e3b/franka_emika_panda) containing `panda.xml`, `LICENSE` and `assets/`. The importer checks [file hashes](../panda_lab/data/menagerie.json). Skip this import for an existing verified installation.

```bash
export EMBODIED_DATA
python3 -B -S -c 'from pathlib import Path; from panda_lab.assets import install; import sys; install(Path(sys.argv[1]))' "${PANDA_DIR:?Set the local Panda directory}"
```

```bash
: "${EMBODIED_DATA:?Set the external data directory}"
: "${SIM_PY:?Set the Panda Python executable}"
: "${RUA_PY:?Set the inference Python executable}"
: "${RUA_MODEL:?Set the local checkpoint directory}"
: "${RUA_GPU:?Choose one free BF16 GPU}"
export EMBODIED_DATA OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
work=$(mktemp -d "$EMBODIED_DATA/rua-study.XXXXXXXX")
study="$work/run"
echo "$study"
export HF_HOME="$work/hf" XDG_CACHE_HOME="$work/cache" TMPDIR="$work"
export CUDA_CACHE_PATH="$work/cuda" TRITON_CACHE_DIR="$work/triton" HF_HUB_OFFLINE=1
python3 -B -S -m unittest easyembodied.tests.test_rua_study
python3 -B -S -m easyembodied.rua_study register --out "$study" --layouts 12
CUDA_VISIBLE_DEVICES="" "$SIM_PY" -B -m easyembodied.rua_study collect --out "$study" --workers 5
CUDA_VISIBLE_DEVICES="$RUA_GPU" "$RUA_PY" -Bu -m easyembodied.rua_study infer --out "$study" --model "$RUA_MODEL"
python3 -B -S -m easyembodied.rua_study score --out "$study"
python3 -B -S -m easyembodied.rua_study verify --out "$study"
python3 -B -S -m easyembodied.rua_study lesson --out "$study" --html "$work/lesson.html"
```

For a small wiring check set `--layouts 1`. A one-layout run overlaps the first layout of the full panel. Keep it separate. Each complete run has a new destination. A partial run cannot be scored. Use Python 3.10+ for the standard-library steps.

### Registered comparison

- Use layouts 8000–8011 with tray forces 0, 0.7 and 1.06 N, keeping force variants together. Freeze the hashes of all four inputs at tick 72, before simulating either action. [The existing collector](../easyembodied/intervention/collect.py) restores the same integration state and controller bias for each branch. Both roll to termination. A successful task includes placing the cup and closing the door.
- All prompts share the fixed `protect_progress` plan, the same two 47 × 47 wrist views, capture ages and previous estimate to 0.1 mm. Only the added information changes. The model never receives layout, applied force, absolute cup pose or branch scores. The CPU monitor runs once on the shared prefix even when its signal is hidden.
- Ask once with **reuse** listed first and once with **inspect** first. The first letter wins an exact tie in the raw ballot. Require two matching, untied winners to accept a proposal. Otherwise keep **reuse**. A separate sensitivity analysis replays each order alone and the original first-letter tiebreak. The softmax over the two letters is a preference score. It does not estimate the probability of completing the task.
- The primary comparison is the change in success rate from hidden to uncapped JEPA. Resample whole layout means 4,000 times with seed 773. Check the capped and depth inputs, both constant policies, a displacement threshold of 8 mm and a raw JEPA threshold of 1.0. Report action changes, rescues, losses, unnecessary checks and [physical utility](../easyembodied/intervention/study.py). Utility excludes GPU waiting. Equal success can hide extra time or an unnecessary check.

| Condition | Added to the common evidence |
|---|---|
| No forecast | No motion signal |
| Capped peak | Maximum over 19 realized JEPA error-to-limit ratios, clipped at six and displayed to three decimals |
| Full peak | The same maximum before clipping, displayed to three decimals |
| Surface drift | Distance in the horizontal plane between the visible cup centroids at ticks 54 and 72 from the fixed depth camera, to 0.1 mm. This can include changes in visibility. JEPA is hidden. |

The capped condition recreates only the ceiling. It still uses acquisition ages like the other three conditions. An archived value of six cannot recover the uncapped maximum. Compute the raw value from the original monitor.

### Check the evidence

`manifest.json` records the design and source hashes before sampling. `physics.jsonl` preserves the 19 decision-time sensor frames, JEPA residuals, snapshot hashes and both physical branches. The inference process only needs the manifest, `collection.json`, `requests.jsonl` and the local checkpoint. It does not open the branch file. Requests are in digest order. Equal images, ages, target and displayed signal use one cached pair. The first line of `votes.jsonl` describes startup. Each later line has both raw scores, probability mass on the two letters, prompt hashes, selected tools and timings.

`replay.jsonl` joins each case and condition to its input digest and measured outcomes. `summary.json` separates uses from distinct inputs and records all comparisons, including the per-force tables. `card.json` contains bilingual tables. `hashes.json` covers the inputs and reports. The hashes detect changes relative to a trusted copy. They do not prove when an experiment ran.

The standard-library verifier rechecks every input projection, sensor window, pair start, ballot winner, fallback and score. Two optional CPU checks independently repeat the native Panda branches and reconstruct the rendered prompts from the local processor. Use the matching Python environment for each one.

```bash
CUDA_VISIBLE_DEVICES="" "$SIM_PY" -B -m easyembodied.rua_study verify --out "$study" --physics
CUDA_VISIBLE_DEVICES="" "$RUA_PY" -B -m easyembodied.rua_study verify --out "$study" --model "$RUA_MODEL"
```

The first checks the original controller with the monitor still active after the decision. It compares decision-time observations, targets, success, times and final integration hashes. The second hashes local weights and processor files, regenerates both prompt strings for every request and checks uniqueness including the wrist images. It performs no forward passes.

### Three cases, one layout

The first registered layout illustrates why a missed check and a slower recovery deserve separate counts. Cases 1–3 in the CLI share wrist images taken 54 and 27 ticks before the decision. Each force has its own snapshot, and both action branches start from that snapshot. The fixed depth camera supplies a different view.

| Force | Full peak | Surface drift | Reuse at tick 72 | Rescan at tick 72 |
|---|---:|---:|---|---|
| 0 N | 0.429× | 0.0 mm | Success in 17.44 s | Success in 17.44 s |
| 0.7 N | 9.233× | 13.5 mm | Cup tipped or dropped at 5.44 s | Success in 17.44 s |
| 1.06 N | 9.600× | 32.5 mm | Success in 23.76 s after a later check | Success in 17.44 s |

Both moving cases display 6.000× under the ceiling. The larger disturbance still permits recovery. At 0 N, both paths finish at the same state, while the rescan incurs a 0.025 check fee. In seven of the 36 reuse branches, the controller requested a later measurement. The decision counts concern tick 72 only. The replay and lesson also show later or total checks.

For this run we first checked the collection pipeline on layout 8000 under the same protocol. Its three observations and six endpoints matched the corresponding full-panel rows. Only the 12-layout panel enters the statistics. We separately reran the original, uninstrumented Panda controller and matched all 36 decision observations and all 72 final states, action targets, times and success labels.

## Measured result

**Changing the input changed votes but left all final actions unchanged.** Each row covers 36 decisions. “Rescan second” and “Rescan first” count raw rescan votes in the respective menu orders. The last column replays only the rescan-first order, including its first-letter tiebreak.

| Input | Rescan second | Rescan first | Agreed | Any tie | Fallback | Strict successes | Rescan-first successes |
|---|---:|---:|---:|---:|---:|---:|---:|
| No forecast | 0 | 0 | 36 | 0 | 0 | 24 | 24 |
| Capped peak | 0 | 27 | 9 | 5 | 27 | 24 | 34 |
| Full peak | 0 | 24 | 12 | 6 | 24 | 24 | 32 |
| Surface drift | 0 | 22 | 14 | 2 | 22 | 24 | 34 |

No strict policy chose an immediate rescan. Compared with reuse there were zero rescues and zero new failures. Compared with the 8 mm and 1× rules, which both rescanned 24 times and succeeded 36 times, each strict policy missed 12 recoverable cases. Rescanning in all 36 cases also succeeded 36 times. The primary difference was zero percentage points. Its layout bootstrap interval [0, 0] reflects identical actions in these 12 layouts. It cannot establish equivalence elsewhere.

In case 2, the full peak produced rescan scores 0.2451 and 0.5312. The split forced reuse and the cup fell. With no force in case 1, even 0.429× produced a split, and the same fallback avoided an extra measurement. Clipping hid 24 peaks. Restoring the peaks changed three reversed ballots, each moving from an exact tie to a preference for reuse. The single-order column shows sensitivity to presentation. Selecting the better order after examining outcomes would bias the comparison.

The 144 condition uses reduced to 96 distinct inputs and 192 measured serial forwards, plus four synthetic warmup forwards. A shared NVIDIA A800 80GB PCIe ran BF16. Median and p95 pair times were 5,065.08 and 7,222.42 ms. All 96 pairs exceeded a 40 ms tick. Median single-ballot time was 2,529.07 ms. Peak PyTorch allocation was 10,488.75 MiB with 10,534 MiB reserved. The worker used the PyTorch fallback for linear attention and reported unavailable validation for axial rotary settings. Times include prompt preparation and synchronized inference, excluding load, warmup and transport. These are offline consequences of saved choices, with no real-time actuation or physical robot test.

## Portable files

The following commands write separate deterministic ZIP files. Extract both in the same new directory. Open `lesson.html` or run `python3 -B -S -m easyembodied.rua_study verify --out run`. The evidence directory includes all inputs and recorded votes. Fresh model and simulation runs still require the external dependencies above.

```bash
python3 -B -S -m easyembodied.rua_study.bundle "$work/rua-study-source.zip"
python3 -B -S -m easyembodied.rua_study.bundle "$work/rua-study-evidence.zip" --evidence "$study"
```
