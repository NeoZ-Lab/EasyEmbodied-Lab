# EasyEmbodied Lab · Model comparison guide

**Author ZZH** · [简体中文](model-guide.zh-CN.md) · [Start here](../README.md) · [Studio](studio.md) · [Architecture](architecture.md)

The wrist camera took a picture. Then the cup moved. How can the arm tell whether it needs a new measurement?

Open [demo/index.html](../demo/index.html) locally in a recent browser. You can rotate the scene to see the gripper and cup from above. We drew them from recorded MuJoCo poses and left out the robot’s body and some furniture to keep the grasp visible. The file works offline.

## Your first comparison

Change the policy on A. Leave B on the original combination of models and rules. Up to the decision, both sides have exactly the same history.

1. Select 01 (`shift-1`). Both sides start at frame 72. A starts with JEPA off and Fast-RUA on. Click **See split**, then **Outcome**. A reaches for the old position and misses. B measures again and finishes the task.
2. Turn on JEPA for A. Now both arms check the position. Turn off Fast-RUA on A and the threshold rule still works. Why did B rescan? Showing Fast-RUA the error changed one answer. With the votes split, the threshold rule decided.
3. Choose 04 (`shift-447`) and set A to **JEPA only**. JEPA raises an alert. Fast-RUA still recommends the old position in both votes. B follows that advice and fails. A measures again and succeeds.
4. In **Episode**, compare `g1-6` and `g1-3`. The fingers are 114 mm apart in both. Fast-RUA consistently recommends holding. Look down from above. Where is the cup between the fingers in the one case where the controller allows that action?

Press `Space` to play or pause and `←` or `→` to step through frames. `R` takes you back to the decision. `J` and `F` toggle JEPA and Fast-RUA on A. Drag to rotate and scroll to zoom.

The four numbered shortcuts open selected cases. The **Episode** menu lists all eight. Group statistics cover 108 decisions. Switching languages leaves measurements and original model prompts unchanged.

## What runs on your computer

| Entry point | Computed during use | Supplied as records |
|---|---|---|
| [Offline viewer](../demo/index.html) | Runs one of two small JEPA predictors in the browser and checks 34 aligned samples per case. Draws the chosen branch from recorded poses. | Sensor inputs, predictor weights, Flash plan, Fast-RUA scores and simulated trajectories for eight cases. |
| [First Lab](../first_lab/README.md) | Calls your `choose(obs)` function, recomputes the reference policies, then scores the chosen actions. | Scalar measurements, ballot scores and terminal results for 108 decisions and 276 action branches. |
| [Panda Lab](../panda_lab/README.md) | Runs CPU MuJoCo, computes the Panda predictor and executes two branches from a shared decision state. | Task plan, calibrated predictor, scores indexed by the observation and results for verification. Requires separate Panda assets. |
| [Studio](studio.md) | Runs interactive physics, supports previews and rewinds, and displays the larger archive. | A matching external research archive is required. Live large-model inference is optional, disabled by default and needs additional software and weights. |

From the repository root, try the following commands with Python 3.10 or later. They use only the standard library.

```bash
python -m first_lab
python -m first_lab --case shift-447
python -m first_lab --lang zh
python -m first_lab --json
```

In [first_lab/my_policy.py](../first_lab/my_policy.py), change only Panda’s rule. Return `"inspect"` when `obs.ratio > 1` and `"reuse"` otherwise. Run it again. In the shifted group, `mine` should improve from 17/24 to 24/24.

The [evaluator](../first_lab/evaluation.py) collects every choice before it reads the outcomes. Browser exports include those outcomes, so keep the full file away from your policy.

To run new physical branches, follow the [Panda setup](../panda_lab/README.md) with Python 3.12. You may supply compatible local assets or explicitly choose the external download. Then run `python -m panda_lab --case shift-447`. This recomputes the physics and the small predictor. It uses stored Fast-RUA scores only on a matching observation. None of these three entry points requires a GPU, an upstream model checkpoint or a cloud API.

### Try a new disturbance

In the [nine-force report](../panda_lab/example.html) the tray gets nine different pushes from the same start. Set the threshold to 1×, 12× and 20×. How many checks can you save before you lose a grasp? This page uses the full error peak. There were no matching Fast-RUA scores for these observations. Try [another seed](../panda_lab/README.md#test-your-own-tray-disturbance) to see if the same rule holds up.

## A field guide to the eight examples

Times run from reset to the end of the episode in simulated seconds. A failure can end early. Compare times only when both attempts succeed. Model loading, inference and network waits are separate.

| Example and frame | What to inspect | Who decided and what happened |
|---|---|---|
| `shift-1` · 72 | The two wrist images predate the shift. The peak error is about 16.95× the threshold. The prompt caps it at 6×. | With the error, the reverse vote changes to rescan. The controller falls back to JEPA. Reuse fails at 5.44 s. Rescan succeeds at 17.44 s. |
| `g1-6` · 546 | The error ratio is 1.02449×, shown as 1.024× in the prompt. The gap is 114 mm and the cup offset is 1.24 mm. | Both orders recommend holding for 0.72 s. Geometry allows it. Holding succeeds at 46.32 s and regrasping at 49.24 s. Geometry alone also chooses to hold. |
| `g1-3` · 546 | Both orders recommend holding. The images show misalignment. The model prompt omits the numeric offset along the cabinet depth. | The local check measures 106.78 mm, above the 42 mm limit. It vetoes the hold and realigns. Holding fails, realigning succeeds. |
| `shift-447` · 72 | Both menu orders choose reuse with or without the error. | Consensus overrides the threshold. The combined policy fails. JEPA alone succeeds. |
| `g1-2` · 546 | The error is about 0.081×. Compare the displayed scores with the alert condition. | No alert. The controller lifts successfully. The scores show what RUA would have suggested if asked. |
| `g1-4` · 546 | The ratio reaches 3.32145× but the gap is 67.92 mm and offset is 0.47 mm. | The two orders disagree. Geometry selects lift. Both lift and realignment succeed, with lift finishing earlier. |
| `normal-1` · 72 | Compare the old images with `shift-1`. The stable cup produces a peak of 0.116×. | The split vote falls back to the threshold. Reuse and rescan both succeed in 17.44 s. Rescanning reads the sensor again. |
| `g1-0` · 546 | Holding and lifting tie for the top score in the reverse menu with the error present. | The first tied menu entry wins, then geometry checks the action. Both orders select hold even though one has a tie. |

## Follow the signal from prediction to execution

**Flash picks a plan.** Before the experiment we showed V4.1 Flash two household plans. We reversed their order and asked again. Both times it chose `protect_progress`, which means keeping the work already done. That’s also the local default. G1 reuses the same goal. The controller plans the motion and enforces physical limits. Replaying this plan makes no new Flash request.

**JEPA predicts a few steps ahead.** At tick `t`, the model predicts what the robot will sense at `t+3`. The controller runs at 25 Hz, so we have to wait 120 ms to find out how close the prediction was.

The [arm predictor](../playground/predict.py) and [finger predictor](../playground/finger_watch.py) encode the observations at `t−2`, `t−1` and `t` as vectors. They use the latest vector, the two changes between consecutive vectors and the normalized command already sent. The model predicts a change and adds it to the latest vector. When the observation at `t+3` arrives, the code compares its encoding to the prediction using root mean square error (RMSE).

- **Panda** uses the state of the arm tip and gripper, plus landmarks from depth and segmentation. Each frame’s error is divided by the threshold for that phase. The resulting ratio is capped at 6 and rounded to three decimal places. The decision uses the largest ratio from the last 19 frames. That’s why the graph can show a higher peak than the prompt.
- **G1** uses finger joint positions, velocities and the closing target. When the jaws close, the controller averages the last four RMSEs and divides by a threshold set at the 99th percentile of normal validation episodes. It records five decimal places. The grip check also uses jaw spacing and a signed offset from the fingers to the cup center. Distance to the center of the coaster is a separate measurement.
- **To check the numbers**, [predictor.js](../playground/static/predictor.js) aligns the times and compares the predicted and measured vectors, raw RMSE and smoothed scores with the archive. The maximum absolute difference must be below 0.00015. The final ratio must match within 0.00055 and produce the same alert. A ratio of 1× is right at the threshold. Anything above 1 triggers the rule. The ratio doesn’t estimate failure probability.

**Fast-RUA chooses from a list.** Each case has four votes. We show or hide the JEPA error, then try both orders of the actions for each setting. Images and other measurements stay fixed.

Scores are normalized preferences for the candidate letters. A score of 0.9 doesn’t mean the action has a 90% chance of succeeding. If several actions tie for first, the earliest of them in that list wins. The 432 votes across 108 cases can include repeated use of a prediction for identical inputs.

**The controller makes the final decision.** You can follow these rules in the [policy code](../first_lab/policy.py).

- Panda follows `reuse` or `inspect` if both votes agree. When they differ, it compares the JEPA error with the threshold.
- G1 keeps `lift` when the ratio is at most 1. Above 1, a split vote sends the decision to the [geometry rule](../playground/finger_policy.py). It chooses `align` if it cannot measure the offset, its magnitude exceeds 42 mm or the finger gap is below 55 mm. Otherwise, it chooses `hold` for a gap over 83 mm and `lift` for a smaller gap or exactly 83 mm.

Even with matching votes, G1 checks the recommendation. It lifts only when the geometry rule also allows a lift. It rejects a hold if the rule calls for a new grasp. It always allows a recommendation to realign.

## Compare the right policies

| Policy | What changes |
|---|---|
| `base` | Reuse the cup position or lift immediately. |
| `always` | Always rescan on Panda or realign on G1. |
| `jepa` | Skip RUA and use only the threshold to decide whether to rescan or realign. |
| `no_jepa` | Omit the scalar from RUA and disable the JEPA trigger and fallback. Check both orders. Panda reuses the old position on disagreement. G1 keeps geometry checks. |
| `mask` | Hide only the scalar from RUA. Retain the JEPA trigger and fallback. This isolates the effect of that prompt field. |
| `blind` | Follow the forward vote without the scalar or any additional checks. |
| `raw` and `reverse` | Follow the top choice from one menu order with the scalar included. Skip the second vote and the guards. |
| `geometry` | Use only gap and offset on G1. |
| `mixed` | Apply the combined policy above. This is side B in the viewer. |

Each entry counts successful simulated episodes. All methods within one row use the same decision points.

| Group | Base | Always check | JEPA only | JEPA off | Hide scalar | RUA forward | Geometry | Combined B |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Panda stable (24) | 24 | 24 | 24 | 24 | 24 | 24 | — | 24 |
| Panda moved (24) | 17 | 24 | 24 | 17 | 17 | 17 | — | 23 |
| G1 grasp (60) | 24 | 60 | 60 | 60 | 60 | 36 | 60 | 60 |

**Which policy is the reference?** The browser reports how B did against A. First Lab compares each row with `mixed`. There, a positive `mean_saved_s` means the row was faster on average in the cases where both succeeded. The JSON output includes all the reference methods.

In 23 of 24 trials with a moving cup, Fast-RUA disagreed with itself and the threshold decided. In the one case where both votes agreed, both were wrong. Compared with `no_jepa`, B changed 23 actions and finished 6 more tasks. Compared with `jepa`, it finished 1 fewer.

G1 had 13 cases with no alert, 12 accepted suggestions, 13 split votes and 22 suggestions rejected by the grip check. Combining the models saved about 1.25 simulated seconds on average over JEPA alone. The geometry rule on its own picked the same action as the combined policy in every case.

These 60 decisions came from 12 starts with 5 conditions each. Performance on new layouts and real robots remains untested.

## Check VLA interventions

The LIBERO study uses a separate vision-language-action policy, π₀.₅-JEPA, and visual teacher records. Its results are outside the 108 cup decisions. Open [vla_lab/analysis.html](../vla_lab/analysis.html) locally or run `python vla_lab/check.py` to review 72 development episodes and 143 policy–budget combinations (13 policies × 11 budgets). The [VLA exercise](../vla_lab/README.md) works without Studio or upstream weights.

For fresh runs, the [LIBERO research runner](libero.md) has an independent CPU baseline and an optional three-model GPU experiment. Compare a scheduled fork with a calibrated monitor. A user-scheduled fork alone cannot establish that JEPA alerted at the right time.

### Optional Studio investigation

The two routes below need the [separate Studio assets and a running service](studio.md). Append each route to your local service address. The command-line tools need only the configured Studio environment and data.

- At `#/fork?seed=37&frame=60`, visual and gripper-width errors trigger a recovery request. At `#/fork?seed=37&compare=signal&frame=85`, compare scores on a fixed menu with and without the visual error. The original episode used a dynamic menu. Keep the menu fixed when attributing a change to an input.
- At `#/study?case=d01&a=P2&b=P3&frame=95`, compare the two policies. Set `a=P3&b=reverse` to inspect order sensitivity. Of 72 development episodes, 48 allowed a second decision. Adding the error alone to the fixed menu changed none of those choices. With an unrestricted budget, P3 rescued six baseline failures and turned 17 successes into failures. The development set has informed policy design.
- `./studio models --html` repackages the Studio viewer from existing files. `./studio models --refresh --workers 6` recomputes 276 physical continuations using stored scores. Both commands write under `$EMBODIED_DATA/playground/showcase/models/` and can overwrite existing files. Use a separate data copy for experiments. The repository’s viewer at `demo/index.html` has its own geometric renderer and remains independent of these commands.
