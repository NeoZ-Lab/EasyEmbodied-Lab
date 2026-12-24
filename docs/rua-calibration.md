# EasyEmbodied Lab · Can averaging the two Fast-RUA votes help?

**Author ZZH** · [简体中文](rua-calibration.zh-CN.md) · [Input study](rua-study.md) · [Decision rules](../easyembodied/rua_calibration/plan.py)

In the [first 36 Panda cases](rua-study.md), showing the full JEPA error peak changed 24 answers when the options were reversed. **It never changed the arm’s action.** The controller followed Fast-RUA only when both orders produced the same outright winner.

Could the scores still be useful? This time we average them and use those earlier cases to decide how high a score should trigger another measurement.

We used all 36 earlier cases for development and fixed the rules before simulating the new cases. Fast-RUA ran locally in BF16. For each new start, MuJoCo ran both possible actions. We matched the new votes to those outcomes offline. No model training, scheduler, remote service or API key is required.

## Read the experiment

At tick 72 the open gripper is over the earlier cup estimate. A **reuse** decision keeps that target. **Inspect** requests a new wrist measurement now. A later recovery can still measure the cup even after reuse. Both choices start from the same integration state and controller bias. The outcome includes placing the cup, closing the sliding door and retreating.

The same two older wrist images, their capture ages and the earlier estimate enter every request. The **peak** condition adds the largest uncapped error-to-threshold ratio over the 19 realized state-JEPA predictions ending at tick 72. The **surface** condition instead adds horizontal drift between the visible surface centroids at ticks 54 and 72. These centroids come from the fixed depth camera and depend on visibility. The **blind** condition omits both signals. Hidden signals remain available for scoring the matched controls. The model sees no reset IDs, disturbance labels, physical ground truth or future events.

Let `p` be the two-letter score for inspect with reuse listed first and `q` the corresponding score with inspect listed first. These are conditional softmax scores over two letters. They do not estimate grasp success. Swapping the two recorded scores leaves their mean unchanged. The resulting action can still be wrong or unnecessary.

| Rule | Decision |
|---|---|
| Strict | Require two matching winners, excluding any exact tie. Otherwise reuse. |
| Single order | Take the raw winner for that order. A tie selects the first letter, as in the worker. Both orders are reported. |
| Mean, fixed | Inspect if `(p + q) / 2 > 0.5`. |
| Mean, fitted | Compare the same mean against a development-only threshold. |
| Single order, fitted | Fit one threshold for `p` and a separate one for `q` with the same procedure. |
| Sensor controls | Inspect for drift above 8 mm or a peak above 1× in separate rules. Also fit one cutoff per sensor on the same development data. These rules use the original unrounded sensor values. |
| Constant controls | Always reuse, always inspect. |

The [registration](../easyembodied/rua_calibration/plan.py) evaluates every midpoint between distinct development scores plus −1 and the highest observed score. The two endpoints cover all and zero development checks. A value exactly at the threshold selects reuse. Select maximum mean physical utility, breaking ties by fewer checks and then the larger threshold. The same procedure applies to the two single-order scores, their mean and each direct sensor. No threshold is refit on the new cases.

Physical utility starts at 1 for success and 0 for failure. Subtract 0.004 per simulated second, using 64 s for failures. Subtract another 0.025 for an immediate check, 0.005 per realignment and 0.04 per violation. GPU waiting is excluded. A fresh run must record latency separately. The primary difference is **full-peak fitted mean minus full-peak fixed mean in utility**. The 95% percentile interval resamples entire layout means 4,000 times with seed 773. It conditions on the fitted rules and these force levels. Other comparisons are descriptive.

### Development cutoffs

The original 12 layouts, seeds 8000–8011, each had 0, 0.7 and 1.06 N variants. The fitted rules are recorded in `manifest.json` with every candidate threshold and its development utility. A threshold of −1 makes inspection unconditional. Such an action requires no deployment inference.

| Condition | Reuse first | Inspect first | Mean | Mean checks / 36 |
|---|---:|---:|---:|---:|
| Full peak | −1 | −1 | −1 | 36 |
| Visible drift | 0.189025 | 0.330262 | 0.259643 | 24 |
| Blind | −1 | −1 | −1 | 36 |

The direct fitted cutoffs were 4.060879 mm and 8.694637×. The negative thresholds matter. Both the full-peak and blind fitted mean rules collapse to the same constant action. Any difference from a fixed 0.5 cutoff for those conditions is also achievable without calling Fast-RUA. The visible-drift condition tests an observation-dependent cutoff.

Why did −1 win? With no motion signal, all three forces for a layout show identical inputs. Each development layout contains exactly one reuse failure. Dropping all three checks on any layout loses a recovery. With the full peak, the best nonconstant mean cutoff (0.312196) saved three checks but lost one success. Its development utility was 0.87118 versus 0.90191 for always inspecting. With visible drift, the chosen cutoff saved twelve checks and preserved all 36 successes. These observations explain the development selection. The cutoffs remain frozen for testing.

## Reproduce or verify

For the archived run, extract the source ZIP and evidence ZIP into one fresh directory. From that directory run the following commands with Python 3.10+. They require only the standard library. `--dev dev` checks the full original 36-case record against the saved calibration inputs.

```bash
python3 -B -S -m unittest easyembodied.tests.test_rua_calibration
python3 -B -S -m easyembodied.rua_calibration verify --out run --dev dev
```

To generate new votes and branches, first complete the [input study](rua-study.md) or unpack its original evidence. Set `DEV` to the directory containing its `hashes.json`. Use the same local checkpoint, pinned robot files and separate CPU and inference environments as in that guide. The worker checks for 19 GiB free and limits the PyTorch allocator to 16 GiB on one BF16 device.

```bash
: "${EMBODIED_DATA:?Set the external data directory}"
: "${DEV:?Set the completed input study directory}"
: "${SIM_PY:?Set the Panda Python executable}"
: "${RUA_PY:?Set the inference Python executable}"
: "${RUA_MODEL:?Set the local checkpoint directory}"
: "${RUA_GPU:?Choose one free BF16 GPU}"
export EMBODIED_DATA OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
work=$(mktemp -d "$EMBODIED_DATA/rua-calibration.XXXXXXXX")
study="$work/run"
echo "$study"
export HF_HOME="$work/hf" XDG_CACHE_HOME="$work/cache" TMPDIR="$work"
export CUDA_CACHE_PATH="$work/cuda" TRITON_CACHE_DIR="$work/triton" HF_HUB_OFFLINE=1
python3 -B -S -m easyembodied.rua_calibration register --out "$study" --dev "$DEV"
CUDA_VISIBLE_DEVICES="" "$SIM_PY" -B -m easyembodied.rua_calibration collect --out "$study" --workers 5
CUDA_VISIBLE_DEVICES="$RUA_GPU" "$RUA_PY" -Bu -m easyembodied.rua_calibration infer --out "$study" --model "$RUA_MODEL"
python3 -B -S -m easyembodied.rua_calibration score --out "$study"
python3 -B -S -m easyembodied.rua_calibration verify --out "$study" --dev "$DEV"
```

Optional independent CPU checks and packaging use the same variables.

```bash
CUDA_VISIBLE_DEVICES="" "$SIM_PY" -B -m easyembodied.rua_calibration verify --out "$study" --physics
CUDA_VISIBLE_DEVICES="" "$RUA_PY" -B -m easyembodied.rua_calibration verify --out "$study" --model "$RUA_MODEL"
python3 -B -S -m easyembodied.rua_calibration.bundle "$work/rua-calibration-source.zip"
python3 -B -S -m easyembodied.rua_calibration.bundle "$work/rua-calibration-evidence.zip" --evidence "$study" --dev "$DEV"
```

`development.json` preserves the earlier scores and outcome summaries used to fit thresholds. The new simulation commits input hashes before either continuation. The GPU worker reads only `collection.json`, `requests.jsonl`, local sources and local model files. `votes.jsonl` stores the two raw ballots, scores, letter mass, prompt hashes, token counts, times and allocator peaks. Join the `input` key in `replay.jsonl` to the vote's `id`. Each replay row records all decisions and both outcomes. `summary.json` includes the pooled, unseen-force and force-specific comparisons. `card.json` contains bilingual tables. `hashes.json` detects changes relative to a trusted copy.

## Measured test panel

The new layouts were seeds 8200–8223. All 24 had 0, 0.4, 0.55, 0.7 and 1.35 N variants. The 0.4, 0.55 and 1.35 N forces were unseen in the 36-case calibration panel. No test reset, decision state, wrist pair or observation digest matched development. Repeating the uninstrumented Panda controller reproduced the observations at all 120 snapshots and all 240 terminal states, target commands, times and success labels.

Each rule receives one action opportunity per snapshot. The 27 rules give 3,240 recorded decisions on those same 120 snapshots. The three input conditions account for 360 logical uses. At prompt precision, the full peak had 120 distinct inputs, surface drift 112, and the blind input 24. Reusing 104 exact matches left 256 distinct requests. All strategies share these measured ballots. The forward count covers only the actual GPU work.

### Did averaging help?

**The fitted mean showed no added benefit over fitting the reuse-first ballot alone.** Their actions matched on all 120 cases in each of the three conditions. The raw orders disagreed on 91 full-peak cases (17 with ties), 61 drift cases (6 with ties) and no blind cases. The table shows successes / immediate checks for each replay over the same 120 cases.

| Input | Strict | Reuse first | Inspect first | Mean > 0.5 | Fitted reuse first | Fitted inspect first | Fitted mean |
|---|---:|---:|---:|---:|---:|---:|---:|
| Full peak | 96 / 0 | 96 / 0 | 115 / 91 | 96 / 0 | 120 / 120 | 120 / 120 | 120 / 120 |
| Surface drift | 96 / 0 | 96 / 0 | 120 / 61 | 100 / 9 | 120 / 92 | 120 / 91 | 120 / 92 |
| Blind | 96 / 0 | 96 / 0 | 96 / 0 | 96 / 0 | 120 / 120 | 120 / 120 | 120 / 120 |

The primary comparison changed all 120 actions. It rescued 24 failures, created zero new failures and lowered utility in the remaining 96 cases. Mean ΔU was **+0.212197**, paired 95% interval **[+0.211144, +0.213251]**. The success difference was +20 percentage points. Every layout had exactly one rescue in five cases, so both interval endpoints for success equal +20 points. This is a comparison of two constants. The 0.5 cutoff always reused, and the fitted cutoff always rescanned. The same change was possible with blind input.

| Rule | Success | Immediate checks | Mean U |
|---|---:|---:|---:|
| Always reuse | 96 | 0 | 0.690043 |
| Always inspect | 120 | 120 | 0.902240 |
| Drift > 8 mm | 118 | 56 | 0.896469 |
| Fitted drift threshold | 120 | 73 | 0.912240 |
| JEPA > 1× | 120 | 86 | 0.909407 |
| Fitted JEPA threshold | 120 | 58 | 0.915740 |
| Fast-RUA · fitted surface mean | 120 | 92 | 0.908073 |

The fitted drift-prompt mean saved 28 checks over always inspecting. It needed 34 more than the fitted JEPA rule, with no extra successes and a paired ΔU of −0.007667 [−0.009208, −0.006125]. Both completed all 72 unseen-force cases. The raw inspect-first drift ballot was also strong on this panel. Choosing that order after seeing the results would need fresh confirmation.

Two examples from the first new layout show the trade-off. In `pulse-8200-1.35`, the drift-prompt mean was 0.485104. Reuse failed at 5.48 s and the fitted cutoff triggered a successful check, finishing at 17.44 s. In `pulse-8200-0.4`, a mean of 0.381503 also triggered a check. Both actions succeeded at 17.44 s, so the extra check cost 0.025. In `pulse-8201-0.4`, the only disagreement between the two separately fitted drift ballots, the fitted mean likewise spent a check with no improvement.

### Compute and limits

A shared NVIDIA A800 80GB PCIe executed 512 serial BF16 forwards plus four synthetic warmup forwards. The median and p95 for both orders together were 6,091.13 and 7,313.00 ms. Median single-ballot latency was 3,036.64 ms. All 256 pairs exceeded 40 ms. Peak PyTorch allocation was 10,488.75 MiB and peak reservation 10,534 MiB. The worker timed prompt preparation and synchronized inference, excluding load, warmup and transport. It used the PyTorch linear-attention fallback and reported missing validation for axial rotary settings.

The local processor reproduced all 512 image and prompt combinations, token counts and prompt hashes. A separate calculation checked all 11 cutoff searches, 3,240 choices, 39 contrasts and the primary interval. These results concern one simulated task, checkpoint, wording, precision and force grid. A symmetric reduction of two scores cannot rule out bias under different prompts. No action waited for a late GPU result during simulation.
