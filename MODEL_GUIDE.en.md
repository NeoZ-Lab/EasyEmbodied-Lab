# EasyEmbodied Lab · Model comparison guide

**Author ZZH** · [简体中文](MODEL_GUIDE.md) · [Start here](README.md) · [Studio](docs/studio.md) · [Architecture](ARCHITECTURE.en.md)

**The cup moved after the wrist camera took its pictures. Should the arm trust the old position?** Open [demo/index.html](demo/index.html) from your local copy in a recent browser. The file works offline. You can rotate a geometric reconstruction of the gripper and task objects drawn from recorded MuJoCo poses. The illustrations omit robot bodies and some furniture.

## Your first comparison

1. Select shortcut 01, `shift-1`. At frame 72 both sides share one physical snapshot. A starts with JEPA off and Fast-RUA on. B holds the combined policy fixed. Select **See split**, then **Outcome**. A uses the old position and fails. B rescans and finishes.
2. Turn on JEPA for A. Both sides rescan. Turn off Fast-RUA on A. The threshold alone also succeeds. To see why B rescanned, inspect the two vote orders. Adding the error changed one vote, and the disagreement returned the decision to the threshold.
3. Choose shortcut 04, `shift-447`, with **JEPA only** on A. Both Fast-RUA votes favor the old position despite the alert. B follows the votes and fails. A rescans and succeeds.
4. Compare `g1-6` and `g1-3`. Both have a 114 mm finger gap and matching votes to hold. Look at the cup’s position relative to the fingers. Only one suggestion passes the local check.

Press `Space` to play or pause, `←` and `→` to step, `J` and `F` to toggle JEPA and Fast-RUA on A, and `R` to return to the decision. Drag to rotate and scroll to zoom. Switching languages preserves recorded values and original prompts. Four numbered shortcuts open the main examples. Use the **Episode** menu for all eight teaching cases. The group statistics cover all 108 decisions.

## What runs on your computer

| Entry point | Computed during use | Supplied as records |
|---|---|---|
| [Offline viewer](demo/index.html) | Runs one of two small JEPA predictors in the browser and checks 34 aligned samples per case. Draws the chosen branch from recorded poses. | Sensor inputs, predictor weights, Flash plan, Fast-RUA scores and simulated trajectories for eight cases. |
| [First Lab](first_lab/README.md) | Calls your `choose(obs)` function, recomputes the reference policies, then scores the chosen actions. | Scalar measurements, ballot scores and terminal results for 108 decisions and 276 action branches. |
| [Panda Lab](panda_lab/README.md) | Runs CPU MuJoCo, computes the Panda predictor and executes two branches from a shared decision state. | Task plan, calibrated predictor, scores indexed by the observation and results for verification. Requires separate Panda assets. |
| [Studio](docs/studio.md) | Runs interactive physics, supports previews and rewinds, and displays the larger archive. | A matching external research archive is required. Live large-model inference is optional, disabled by default and needs additional software and weights. |

From the repository root, try the following commands with Python 3.10 or later. They use only the standard library.

```bash
python -m first_lab
python -m first_lab --case shift-447
python -m first_lab --lang zh
python -m first_lab --json
```

Edit [first_lab/my_policy.py](first_lab/my_policy.py) and rerun the exercise. For example, try returning `"inspect"` on Panda when `obs.ratio > 1` and `"reuse"` otherwise. Leave the G1 branch in place to isolate the change. The [evaluator](first_lab/evaluation.py) reads outcomes after all choices have been made. The shifted-cup result for `mine` should move from 17/24 to 24/24. The browser export includes the answers, so keep it out of the policy input.

To run new physical branches, follow the [Panda setup](panda_lab/README.md) with Python 3.12. You may supply compatible local assets or explicitly choose the external download. Then run `python -m panda_lab --case shift-447`. This recomputes the physics and the small predictor. It uses stored Fast-RUA scores only on a matching observation. None of these three entry points requires a GPU, an upstream model checkpoint or a cloud API.

### Try a new disturbance

The [nine-force report](panda_lab/example.html) is a separate MuJoCo sweep with one seed. Move the threshold across 1×, 12× and 20×. Note the rescan count as well as the success count. The report uses the uncapped error peak for your rule. Its observations have no matching Fast-RUA scores. [Run the sweep with another seed](panda_lab/README.md#test-your-own-tray-disturbance) to test whether the pattern persists.

## A field guide to the eight examples

The times below are simulated seconds from reset to episode end. A failed episode can end early. Compare elapsed times directly only on joint successes. Measure model loading, inference and network latency separately.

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

**V4.1 Flash supplies a plan.** During preparation, Flash chose between two household plans in forward and reversed order. Both selected `protect_progress`, which is also the local default. G1 reuses this goal. The controller supplies trajectories and geometric limits. Replaying the saved plan sends no Flash request.

**JEPA predicts a future representation.** The project's [arm predictor](playground/predict.py) and [finger predictor](playground/finger_watch.py) use observations at `t−2`, `t−1` and `t` with the issued command. The predictor takes the latest encoding, two successive differences and the normalized command. It adds a predicted residual to the latest encoding. At 25 Hz, the target at `t+3` arrives 120 ms later. Only then can the code compare its target encoding with the prediction using root mean square error (RMSE).

- **Panda** uses end-effector and gripper state plus landmarks derived from segmentation and depth. Each error is divided by a phase-specific threshold, capped at 6 and rounded to three decimals. The maximum over the last 19 frames becomes the decision input. This explains why a chart peak can exceed the number in the prompt.
- **G1** uses finger joint positions, velocities and closing target. At closure, the mean of the last four RMSE values is divided by a threshold calibrated at the 99th percentile of healthy validation runs. The record keeps five decimals. The geometry check also uses the jaw gap and a signed image-based cup offset. The distance to the coaster describes a separate goal.
- **Verification** in [predictor.js](playground/static/predictor.js) checks time alignment and compares predicted and observed vectors, raw RMSE and smoothed scores with the archive. Maximum absolute differences must be below 0.00015. The final ratio must agree within 0.00055 and the alert decision must match. **1× marks the calibration boundary.** A ratio above 1 triggers the threshold rule. The ratio has no probability interpretation.

**Fast-RUA ranks a fixed menu.** Each case has four recorded ballots. They combine two input variants, with and without the JEPA scalar, with forward and reversed menu order. The images and other measurements stay fixed. Scores are normalized preferences over the candidate letters. A score of 0.9 does not mean the action succeeds 90% of the time. Exact ties go to the first tied entry in that ballot. The 432 ballot records across 108 cases can include reused model outputs.

**The controller decides what runs.** Read [the executable policies](first_lab/policy.py) alongside the scores.

- On Panda, matching votes choose `reuse` or `inspect`. A disagreement returns control to the JEPA threshold.
- On G1, a ratio at or below 1 keeps `lift`. Above 1, disagreement falls back to geometry. The [geometry rule](playground/finger_policy.py) selects `align` for a missing offset, an absolute offset above 42 mm or a gap below 55 mm. Otherwise, a gap above 83 mm selects `hold`, and a gap from 55 through 83 mm selects `lift`. A proposed lift needs the local lift verdict. A proposed hold is vetoed when geometry requires realignment. A proposed realignment is allowed.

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

**Read the direction of each comparison.** The viewer reports gains for B against A. First Lab counts wins and losses for the selected policy against `mixed`. A positive `mean_saved_s` in First Lab means the selected policy finished sooner on joint successes. The full list of reference methods appears in the JSON output.

In 23 of 24 shifted Panda cases, disagreement returned control to the threshold. The remaining case was the wrong consensus. Compared with `no_jepa`, B changed 23 actions and completed six more episodes. Compared with `jepa`, B completed one fewer.

G1 had 13 quiet cases, 12 accepted recommendations, 13 disagreements and 22 geometry vetoes. The final action matched geometry alone in every case. The combined policy finished about 1.25 simulated seconds sooner on average than JEPA alone. These 60 decisions cover five conditions at each of 12 starting states. The results establish behavior on these recordings. Transfer to unseen layouts and physical robots remains untested.

## Check VLA interventions

The LIBERO study uses a separate vision-language-action policy, π₀.₅-JEPA, and visual teacher records. Its results are outside the 108 cup decisions. Open [vla_lab/analysis.html](vla_lab/analysis.html) locally or run `python vla_lab/check.py` to review 72 development episodes and 143 policy–budget combinations (13 policies × 11 budgets). The [VLA exercise](vla_lab/README.md) works without Studio or upstream weights.

For fresh runs, the [LIBERO research runner](docs/libero.md) has an independent CPU baseline and an optional three-model GPU experiment. Compare a scheduled fork with a calibrated monitor. A user-scheduled fork alone cannot establish that JEPA alerted at the right time.

### Optional Studio investigation

The two routes below need the [separate Studio assets and a running service](docs/studio.md). Append each route to your local service address. The command-line tools need only the configured Studio environment and data.

- At `#/fork?seed=37&frame=60`, visual and gripper-width errors trigger a recovery request. At `#/fork?seed=37&compare=signal&frame=85`, compare scores on a fixed menu with and without the visual error. The original episode used a dynamic menu. Keep the menu fixed when attributing a change to an input.
- At `#/study?case=d01&a=P2&b=P3&frame=95`, compare the two policies. Set `a=P3&b=reverse` to inspect order sensitivity. Of 72 development episodes, 48 allowed a second decision. Adding the error alone to the fixed menu changed none of those choices. With an unrestricted budget, P3 rescued six baseline failures and turned 17 successes into failures. The development set has informed policy design.
- `./studio models --html` repackages the Studio viewer from existing files. `./studio models --refresh --workers 6` recomputes 276 physical continuations using stored scores. Both commands write under `$EMBODIED_DATA/playground/showcase/models/` and can overwrite existing files. Use a separate data copy for experiments. The repository’s viewer at `demo/index.html` has its own geometric renderer and remains independent of these commands.
