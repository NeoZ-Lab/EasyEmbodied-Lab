# EasyEmbodied Lab · When is another look worth it?

**Author ZZH** · [简体中文](intervention.zh-CN.md) · [Home](../README.md) · [Earlier force pilot](results.md) · [Training plan](training.md)

At frame 72, Panda can reach for the last cup position or look again. A large prediction error tells us that something changed. Would a new measurement improve the outcome enough to justify the extra check?

We try both actions from the same MuJoCo state and score each result. A small neural network learns to predict the difference between the two scores. It makes this one choice. The original controller plans the motion, closes the gripper, moves the cup and shuts the door.

## Run a paired study

Use the [Panda environment](../panda_lab/README.md) and any dedicated PyTorch environment, such as the [LeRobot CPU environment](lerobot-libero.md). Set `EMBODIED_DATA` to a writable data volume with the verified Panda assets. Use Python 3.12 from the repository root. The two Python paths below are examples. This study needs no API, remote model or full Studio archive.

For a short CPU walkthrough, append `--config examples/intervention-smoke.json` to the `register` line below. That [small plan](../examples/intervention-smoke.json) runs 26 paired cases and ten training updates per view. Use it to check the workflow. The research results below use the full plan. Keep the two studies in different directories.

```bash
sim="$EMBODIED_DATA/playground/venv/bin/python"
learn="$EMBODIED_DATA/lab-platform/lerobot-venv/bin/python"
work=$(mktemp -d "$EMBODIED_DATA/panda-study.XXXXXXXX")
root="$work/paired"
export CUDA_VISIBLE_DEVICES=""
"$sim" -B -m easyembodied.intervention register --root "$root"
"$sim" -B -m easyembodied.intervention collect train --root "$root" --workers 4
"$sim" -B -m easyembodied.intervention collect validation --root "$root" --workers 4
"$learn" -B -m easyembodied.intervention fit --root "$root" --device cpu
"$sim" -B -m easyembodied.intervention collect test --root "$root" --workers 4
"$sim" -B -S -m easyembodied.intervention report --root "$root"
"$sim" -B -S -m easyembodied.intervention.verify --root "$root"
```

Keep `work` for the experiments below. Collection and scoring use CPU. For GPU training only, use a CUDA build of PyTorch, expose one available GPU with `CUDA_VISIBLE_DEVICES` for the fit command and set `--device cuda`. The first command writes the [predefined split](../examples/intervention.json), cost coefficients and source hashes into a new directory. Each split and the training lock can be written once. Check `summary.json` for results. The [verification command](../easyembodied/intervention/verify.py) checks saved records and recomputes decisions and statistics without simulating the test again. For a different study, choose a fresh directory and disjoint layout parents.

### Try a checkpoint in the standard experiment

```bash
export EASYEMBODIED_INTERVENTION="$root/fit/joint.json"
"$sim" -B -m easyembodied panda --methods reuse,inspect,visual,raw_peak \
    --policy examples/intervention_policy.py --out "$work/learned"
export EASYEMBODIED_INTERVENTION="$root/fit/surface.json"
"$sim" -B -m easyembodied examples/panda-off.json \
    --policy examples/intervention_policy.py --out "$work/no-jepa"
```

Open either output's `index.html` and compare **Custom policy** with the original controls. The [adapter](../examples/intervention_policy.py) reads a JSON checkpoint. The run's `manifest.policy_sha256` identifies the adapter. `manifest.model_sha256` records the checkpoint's internal payload digest. Keep the checkpoint and `fit/freeze.json` with the run to verify the selected weights and the hash of the full JSON file. In our compatibility check on the older `shift-447` example, `joint` chose to rescan with an estimated gain of +1.069. `surface` made the same choice without JEPA. Neither example enters the test scores.

For a custom method, use `model = load_model(file)` and `result = predict(model, obs)` from [easyembodied.intervention](../easyembodied/intervention/__init__.py). The predictor accepts the original `Cup` or its dictionary representation. Only provide the observation. `result["delta"]` is a signed utility estimate, which can exceed one. `result["action"]` is `inspect` for positive gain and `reuse` otherwise. `rescue` and `harm` are class scores. Treat them as uncalibrated. Portable inference uses the standard library.

## What is learned

The [collector](../easyembodied/intervention/collect.py) seals the causal observation before running either action. Both branches restore the same MuJoCo integration state and controller memory. Every case gets the same opportunity, including normal trays. The selector never sees the layout ID, seed, injected force, true object coordinates, future observation or outcome. New forces have no recorded Fast-RUA decisions. The value methods use no language-model vote.

| Input view | Signals passed to the student |
|---|---|
| `depth` | Displacement in millimetres between the first and last visible surface centroids. |
| `jepa` | Peak uncensored State-JEPA error divided by its threshold over frames 54–72. |
| `pair` | Both scalars. |
| `surface` | Displacement, signed changes in x and y, absolute y and signed x offset from the last wrist estimate, recent signed y change and two visible pixel counts. |
| `joint` | The same eight surface features and the JEPA peak. |

The visible surface comes from calibrated synthetic segmentation and depth. It is not a learned RGB detector. The initial wrist position estimate is older than the live depth stream. Each row retains both clocks, 19 sensor readings, command history, prediction origin and due frame, raw error, threshold, censored prompt value and a clipping flag. Scoring uses the raw measurement. If a required sensor is missing, the model raises an error. The independently selectable controller can run without it.

**Utility per branch** is `U = success − 0.004 × charged seconds − 0.025 × first rescan − 0.005 × realignments − 0.04 × goal regressions`. Success is binary. A failure costs the same 64 seconds regardless of when it stops. The time, perception, motion and regression prices are declared research assumptions. Inference cost is separate. `metrics(rows, actions, fees=...)` accepts an extra nonnegative utility charge per decision for scheduling comparisons. The readout of completed-goal regressions is a narrow task signal and does not establish safety.

The label is `ΔU = U(inspect) − U(reuse)`. A frozen intervention is scored on its chosen physical branch. Further scans and retries follow the existing feedback controller. Counts of active rescans refer to the first decision. A rescan can save time even when both actions succeed.

The [training code](../easyembodied/intervention/train.py) standardizes inputs on the training families alone. It fits two SiLU layers of widths 32 and 16. The six outputs are three logits for unchanged success, rescue and harm, plus differences in charged seconds, realignments and goal regressions. The utility estimate combines the softmax and these differences. The loss adds categorical cross-entropy, mean squared error of the three continuous targets and squared error of the utility difference. Time is divided by 64 for training. Each full-batch run uses AdamW, learning rate 0.01, weight decay 0.001 and 300 updates. Every ten updates, score validation utility. Select the highest mean, breaking ties by smaller training seed and then earlier epoch. Save both final and selected weights for seeds 17, 29 and 43. A one-feature cutoff fitted on training utility gives each scalar a simpler comparison.

## First held-out panel

The initial reset varies the cup location in the original workcell. Training used 72 independent resets (3000–3071) and validation used 24 (3072–3095). Each included 0, 0.12, 0.25, 0.4, 0.55, 0.7, 0.85, 1.06 and 1.4 N. After freezing all predictors, 24 other resets (3096–3119) received those nine levels plus 0.19, 0.32, 0.48, 0.63, 0.78, 0.94, 1.2 and 1.5 N. These additional forces were withheld from this fit. They include a level seen in an earlier pilot. This yielded 1,272 decisions and 2,544 physical continuations across the three splits. Reset hashes and causal input hashes were checked across groups.

Each table entry is **successes / first rescans / average utility**. The two columns use the same 24 held-out layout families. The same paired physics serves every listed policy.

| Choice at frame 72 | Nine familiar levels, 216 cases | Eight withheld levels, 192 cases |
|---|---|---|
| Always reuse | 161 / 0 / 0.62421 | 129 / 0 / 0.53650 |
| Always inspect | 216 / 216 / 0.90244 | 192 / 192 / 0.90201 |
| Visible motion > 8 mm | 214 / 104 / 0.90483 | 191 / 115 / 0.90617 |
| JEPA peak > 1 | 216 / 149 / 0.91022 | 192 / 155 / 0.90685 |
| Training cutoff > 6.45281 mm | 215 / 108 / 0.90979 | 191 / 119 / 0.90560 |
| Training JEPA cutoff > 6.55078 | 216 / 103 / 0.91593 | 192 / 116 / 0.91227 |
| `depth` | 216 / 109 / 0.91515 | 191 / 123 / 0.90500 |
| `jepa` | 216 / 103 / 0.91593 | 192 / 120 / 0.91165 |
| `pair` | 216 / 92 / 0.91688 | 190 / 101 / 0.90057 |
| `surface` | 216 / 76 / 0.91666 | 187 / 80 / 0.88316 |
| `joint` | 216 / 78 / 0.91721 | 189 / 89 / 0.89527 |

The validation choice for `joint` was seed 43 at update 280. It rescued 55/55 and 60/63 failed reuse attempts respectively. It also rescanned on 23/161 and 29/129 cases where reuse would have worked. No rescan turned a success into failure in this panel, so there is little evidence for reliable harm prediction.

- On familiar forces the mean difference from the 8 mm rule was +0.01237 with a paired 95% interval of [0.00154, 0.02823]. Against `surface`, which differs only by access to JEPA, it was +0.00054 [−0.00012, 0.00121]. There is no clear isolated JEPA gain here.
- With withheld forces the mean difference from the 8 mm rule was −0.01090 [−0.02902, 0.00132]. The fitted JEPA cutoff had higher observed utility than the selected joint model. Their paired difference (joint minus cutoff) was −0.01700 [−0.03571, +0.00044]. All intervals use 4,000 bootstrap draws of whole layout families, with the same layout on both sides. They condition on the selected models. Multiple contrasts are exploratory.
- The three `joint` seeds succeeded 191, 189 and 189 times at withheld forces. For `pulse-3099-0.63`, the visible surface moved 2.96 mm and the JEPA ratio was 7.52. The model predicted −0.00631 and reused the old position. The measured rescan advantage was +1.15624. The other two failed choices were `pulse-3104-0.78` and `pulse-3109-0.78`. All three rescue scores were below 0.00001. Continuous heads can extrapolate outside a feasible range. For example the `pair` model predicted up to 81.46 seconds of savings on a 64-second budget. These errors were retained.

**Scores become less reliable at withheld force values.** The selected joint predictor's mean absolute error on ΔU rose from 0.03127 to 0.16895. Its rescue Brier score, the mean squared difference between the predicted score and the measured binary outcome, rose from 0.01373 to 0.13568. Lower is better on both metrics. A scheduler that trusts high confidence to skip a check may miss precisely these failures.

The reference runs used MuJoCo 3.3.7, NumPy 2.2.6 for physics and PyTorch 2.9.1 with CUDA 12.8 on one A800 for training. Peak tensor allocation was 65.4 MiB, excluding the CUDA context. Retraining on PyTorch 2.12.1 CPU agreed on all 216 validation actions for four views. `pair` changed one decision. Keep the frozen weights for exact experiments.

Each CPU monitor update including a depth read took a median 1.07 ms and a 95th percentile of 1.58 ms. One of 29,376 updates exceeded the 40 ms period. A first rescan took a median 1.35 ms in the control function. The joint value MLP took about 0.088 ms per call. These measurements exclude startup, branch rollouts and the rest of the control loop. They do not measure end-to-end robot performance.

## Does broader force coverage help?

After seeing the first panel's failures, we started a [separate experiment](../easyembodied/intervention/coverage.py). It uses new families, a separate split lock and independently fitted models. It does not modify the first study. Run the following in the same shell.

```bash
second="$work/coverage"
"$sim" -B -m easyembodied.intervention.coverage dev --root "$second" --workers 4
"$learn" -B -m easyembodied.intervention.coverage fit --root "$second" --device cpu
"$sim" -B -m easyembodied.intervention.coverage test --root "$second" --workers 4
"$sim" -B -S -m easyembodied.intervention.coverage report --root "$second"
"$sim" -B -S -m easyembodied.intervention.verify --root "$root" --coverage "$second"
```

The first command fixes every draw before collection. For each of 72 new training resets (3200–3271), both curricula include the same zero-force case. **Grid** adds the original eight positive forces. **Varied** samples one six-decimal value inside each of eight equal-width bands between 0 and 1.5 N. Each therefore gets 648 examples. The 24 validation resets (3272–3295) and 72 test resets (3296–3367) are shared across curricula. Positive random draws never repeat across groups and exclude the previous force values. Both use the same architecture, optimizer, three seeds and validation criterion.

The declared comparison is `varied/joint` minus `grid/joint` on 576 fresh positive draws, eight per held-out layout. Keep the 72 normal controls separate. Both selected models passed every normal control and each requested one rescan there.

| Selector on positive draws | Successes | Rescans | Average utility |
|---|---:|---:|---:|
| Always reuse | 396 | 0 | 0.55376 |
| Always inspect | 576 | 576 | 0.90184 |
| Original 8 mm rule | 571 | 361 | 0.90120 |
| Original JEPA rule | 576 | 437 | 0.90795 |
| Grid, joint model | 568 | 230 | 0.89743 |
| Varied, joint model | 568 | 293 | 0.89675 |
| Varied, visible surface only | 572 | 285 | 0.90503 |
| Varied, training JEPA cutoff > 6.25521 | 575 | 354 | 0.90979 |

**Randomizing the force did not improve average utility in this comparison.** It fixed seven failures and introduced seven others. One failure persisted. Rescans increased by 63 and mean utility changed by −0.00068 [−0.01481, +0.01521]. The simple original JEPA rule retained all successes at the cost of more rescans. Reconsidering the cutoff from training data saved 83 rescans but lost one success. The comparison depends on the stated prices.

Both curricula selected seed 29 by validation utility. Its test results were the weakest among the three joint checkpoints for each curriculum. Success counts in seed order 17, 29, 43 were 573, 568, 572 for grid and 575, 568, 572 for varied. We kept the validation picks. More independent validation layouts and explicit calibration of rescue scores are reasonable follow-ups. A future comparison needs fresh families. These studies only cover simulated cup locations in a single workcell.

## Reproduction checks and limits

The optional `--coverage` argument above checks both completed studies together. It recomputes the training cutoffs, replays validation decisions to check model selection, verifies the held-out choices and compares the saved statistics. It also checks for shared reset seeds, states, image pairs and observation digests between the two studies. It does not rerun test physics or establish an external timestamp.

The two studies together used 288 physical parents and 3,360 paired cases. In the coverage study the 72 normal training cases were simulated once and reused in both curricula. Across both studies we checked reset states, decision states, wrist image pairs and sealed observation digests for accidental cross-family reuse. The held-out panels contain 10,608 and 31,104 saved decisions respectively. These counts include all seed checkpoints and the selected copies. They describe repeated choices on the same paired cases, not independent episodes.

One useful regression case is `pulse-3345-0.758908`. Both actions finished successfully at 17.44 s. Reuse temporarily lost an already completed subgoal. Rescanning cost 0.025 and realignment 0.005, yet avoided the 0.04 regression penalty. The measured benefit was +0.01. Both joint models chose to check. The coverage test recorded 46,656 JEPA monitor updates. Their median was 1.10 ms and their 95th percentile was 1.66 ms, with no update beyond 40 ms in that run.

| What we compared | Result |
|---|---|
| [Full legacy check](../tools/check_parity.py) with `--task panda --require-all --json` | All 48 cases matched the archived panel. Across JEPA off, monitor and control modes, 144 opportunities and 288 continuations retained the old branch states. |
| Eight instrumented and uninstrumented choices from older examples and training data | All causal observations, 19 residuals, fork states and both final integration hashes agreed. |
| First and second training runs on the same A800, using only the saved development rows | First study matched 30 checkpoint files, five selected exports and one lock file byte for byte. The log contains wall times and was excluded. Coverage matched all 60 checkpoint files, the lock and the training metadata. |
| Exported predictor versus PyTorch on validation data | All selected per-seed actions agreed. The largest absolute estimated utility difference was below 0.000002 across both studies. |
| CPU physics with `--policy` and again with model provenance enabled | Joint and no-JEPA policies on the normal and shifted `447` layouts retained their paired digests. The manifest distinguishes the adapter hash from the checkpoint payload hash. |

Reference runtime versions were Python 3.12.3 throughout, NumPy 1.26.4 in the CUDA training environment and NumPy 2.2.6 in the physics and CPU training environments. The CPU reproduction used PyTorch 2.12.1 from the LeRobot 0.7.1 environment. The value predictor uses PyTorch directly for this supervised, paired utility target. The original Panda controller and predictor assets remain in place. Changing hardware, Python arithmetic, PyTorch or MuJoCo may change measurements or borderline decisions. Fresh collection always records new wall times. Data hashes include those measurements. Exact file hashes above refer only to repeated training from identical development files. When moving a frozen JSON checkpoint to another machine, copy its original bytes, check the saved digest and run the built-in numerical probe via `load_model`. This tests compatibility. A fresh CPU or GPU fit may choose a different checkpoint. Model timing excludes any network transfer. No physical robot was involved.
