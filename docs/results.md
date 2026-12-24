# EasyEmbodied Lab · What the first comparisons established

**Author ZZH** · [简体中文](results.zh-CN.md) · [Home](../README.md) · [Run these examples](experiments.md) · [Next experiments](training.md)

These first integration and reproducibility checks predate AMMA. The teaching cases and four LIBERO tasks were inspected during development. They cannot estimate performance on unseen tasks. See the [subsequent experiments](phase4.md) for trained policies, independent GPU studies and [optional model scheduling](amma.md).

## 1. What did the predictor add to a grasp?

On these 24 pairs a simple depth rule matched the JEPA threshold. **We found no success gain from the more complex selector.** Fast-RUA used recorded votes when the observation digest matched. The state predictor ran in Python during MuJoCo execution.

| Policy | Cup still | Cup moved | Rescues / losses vs reuse on moved cups |
|---|---:|---:|---:|
| Keep the old measurement | 24/24 | 17/24 | 0 / 0 |
| Always rescan | 24/24 | 24/24 | 7 / 0 |
| Visible depth displacement above 8 mm | 24/24 | 24/24 | 7 / 0 |
| Old JEPA ratio above 1 | 24/24 | 24/24 | 7 / 0 |
| Uncensored JEPA ratio above 1 | 24/24 | 24/24 | 7 / 0 |
| JEPA with two menu orders of recorded Fast-RUA votes | 24/24 | 23/24 | 6 / 0 |

- **Fair decision opportunities.** [Earlier code](https://github.com/NeoZ-Lab/EasyEmbodied-Lab/tree/df6ec7b7fec97f94b70076ad060037084dfc92a3) reached the same physical prefix with prediction disabled but offered 0/48 questions. A passive monitor could expose cached advice. Now [the task clock](../playground/practice.py) creates the choice at tick 72. Off, monitor and control each offer all 48 decisions. The two physical continuations share one snapshot. Across the three modes, all 288 branch results agreed with the original controller. These are repeated checks of 96 distinct case/action pairs.
- **Censoring.** 198 of 912 ratios exceeded the historical limit of 6. The peak was censored in all 24 shifted cases. At `shift-447` the measured peak was 17.5225 and the saved prompt said 6. Both votes preferred reuse, which failed at frame 137. Rescanning succeeded at frame 436. The old and uncensored gates agree here because both thresholds are 1. Do not infer exact peaks from a capped record.
- **Observation quality.** The two stored wrist images were identical across conditions in every paired start. At the decision the latest image was 1,080 ms old. The latest successful position estimate was 840 ms old. Keep the original cache ages only for matching. The new depth stream sees the visible cup surface, with displacement 0–2.42 mm for still cups versus 20.70–34.02 mm when moved. That sensor makes this panel easy. Compare sensor access before attributing an advantage to a model.
- **Cost.** On the 17 moved cases where both branches worked, a rescan saved 6.32 simulated seconds on average. Equal elapsed times in the still cases do not measure perception or compute cost. Do not count the short failed branches as time savings.

Reproduce with [the fixed Panda panel](../examples/panda-panel.json) and `python -B tools/check_parity.py --require-all` in the shared physics environment. The test checks both robots. Use `--task panda` for Panda alone. Selectors see only observations up to the decision. The parity tool may read recorded outcomes for verification after the experiment.

### Does a larger prediction error justify another scan?

We varied [tray force](../examples/panda-forces.json) from 0 to 1.5 N at nine levels per start. **At the same success count, the depth rule used 27 fewer scans than the JEPA threshold.** There were 12 independent resets with nine related conditions each. Every policy had the same two actions at tick 72. Inputs excluded the force, seed and branch results. Off, monitor and control had identical shared observations and physical outcomes case by case.

| Selector | Success | Rescans | Rescued / lost vs reuse |
|---|---:|---:|---:|
| Always reuse | 76/108 | 0 | 0 / 0 |
| Always inspect | 108/108 | 108 | 32 / 0 |
| Visible surface moved more than 8 mm | 108/108 | 55 | 32 / 0 |
| JEPA peak above 1, legacy or raw | 108/108 each | 82 each | 32 / 0 each |

On `pulse-901-0.25`, the JEPA peak was 4.729 times its threshold while the visible surface moved just 3.08 mm. Both actions succeeded at tick 436. All 27 disagreements ended in success at the same tick for both branches. Their final physical state hashes matched in 24 cases and differed in three. Over the 76 joint successes, both selectors saved an average of 0.83 simulated seconds versus reuse. The experiment did not measure the cost of activating a sensor.

In Research, give each success 100 points, each failure zero and each scan a hypothetical 10-point penalty. Mean scores are 94.91 for depth and 92.41 for JEPA. Setting the penalty to zero gives both 100. No recorded votes matched any of the 108 cases, so `mixed` always fell back to JEPA. This panel cannot estimate the contribution of RUA. Reuse alone succeeded 0/12 times at 0.95 N and 5/12 at each of 1.06 N and 1.5 N. Risk did not increase monotonically with force. These development cases do not establish generalization.

## 2. What counts as playing a note?

For the right-hand miniature the three existing controls agreed with native Studio on **36/36 runs**, 6,624 controls and 6,660 boundary observations. We used four intervals, 6, 8, 10 and 12 ticks, with zero, two or six ticks of actuator blocking. One tick is 40 ms.

On the eight-tick score with a six-tick block, timed retry missed one of 16 notes, then rejoined 320 ms after its scheduled onset. Extended retry also triggered an extra late note. Both passed the 0.90 threshold. Note F1 distinguished 0.9677 from 0.9375. In the [piano experiment](piano-setup.md), select either audio lane to listen to the measured key edges. The [example policy](../examples/keys.py) is a hand-written score rule. It supplies press requests while G1 joint control and contact physics remain in Studio.

[The data check](training.md) identified 15 copies of one repeated trajectory spanning the old splits. New scores use independent families and keep their tempo and delay variants together. We preserved 8,064 controls and round-tripped 6,576 playing rows through native LeRobot datasets. There were zero exact cross-split matches for state–request rows or within-episode windows of length 16 after warm-up removal. This test does not rule out shared musical patterns.

## 3. Did a pretrained policy actually control LIBERO?

Yes. Each [native run](lerobot-libero.md) first checked a demonstration frame, then reset the model and simulator. Each suite below uses **only task ID 0**, fixed starts 0–4 and seeds 42–46. Numbers in parentheses are failed episodes ending at their native time limit.

| Task | Success | Steps in order | New chunks | Queued steps |
|---|---:|---|---:|---:|
| Spatial · black bowl to plate | 5/5 | 79, 82, 110, 80, 74 | 44 | 381 |
| Object · alphabet soup to basket | 4/5 | (280), 129, 127, 142, 128 | 82 | 724 |
| Goal · open the middle drawer | 5/5 | 118, 122, 112, 121, 114 | 62 | 525 |
| LIBERO-10 · two items to basket | 2/5 | (520), 271, (520), 270, (520) | 211 | 1,890 |
| Total on the selected starts | 16/20 | 3,919 | 399 | 3,520 |

The full second pass matched the first on all stored observations and commands, including 20 terminal observations. It adds no independent samples. We also reproduced the 79-step Spatial episode in a second installation. A 12-step short test produced two fresh chunks and no success. It is excluded from the table.

On the initial CPU run with eight PyTorch threads and Mesa EGL, the median and 95th percentile of fresh `select_action` latency were **1,058 and 1,154 ms**. Queued medians were 1.66 ms. These timings exclude camera preparation, postprocessing, simulation and loading. At 20 Hz the ten consumed actions cover only 500 ms. This CPU setup ran slower than real time. A saved viewer can play faster than the original computation.

On the second pass these three times were 1,060.83, 1,144.57 and 1.62 ms, respectively. We computed percentiles by linear interpolation across individual calls. The recording code changed between passes in `records.py` and, for Spatial, `config.py`. The learned policy and LIBERO adapter were unchanged.

A third pass used a separate environment installed offline from 124 local wheels and the same pinned Hub snapshots and assets. All six runner file hashes matched the second pass. All 3,919 commands and 3,939 observations, including the final frames, agreed. The three latencies were 1,065.25, 1,175.53 and 1.65 ms. All passes included the same four failures. Effective sample size did not triple.

**An action can exceed the declared range.** In 2,597 of 3,919 steps at least one command sent to [the LIBERO integration](https://github.com/huggingface/lerobot/blob/v0.7.1/src/lerobot/sim/integrations/libero.py) was outside [−1, 1]. The gripper accounted for 2,593 steps, the vertical axis for five, with one overlap. Peak magnitude was 1.08714. Robosuite limits and scales motion inputs. The Panda gripper uses their sign. The trace retains the actual command. It cannot establish the magnitude of motor effort.

The pinned demonstration dataset lists only a training split. All four evaluation instructions also occur in its task list. The episode under evaluation is a new simulation. Success here does not establish transfer to an unseen instruction or tell us which specific starts the checkpoint encountered during training.

## 4. Can a user bring a method or a new task?

- The [lesson](experiments.md) matched 108 decisions and 276 outcomes in First Lab. In a separate copy of [recheck.py](../examples/recheck.py), raising the Panda cutoff from 1 to 6 changed 24 choices. Seven became losses, including `shift-447`. The stored ratio never exceeds 6. This is a lesson on censoring, not a threshold selection study.
- With the external [Gymnasium task](../examples/cartpole.py) on seeds 0–3, pushing right and using angle alone reached the 500-step limit 0/4 times each. The separate [feedback policy](../examples/balance.py) reached it 4/4 times. The experiment adds no entry to the built-in registry. This is an extension test with a small number of starts.
- Current coverage includes classic controls, the state predictor, recorded tool votes, a native VLA and user policies. Pretraining a new VLA, training piano imitation and validating multi-model scheduling are outside these results. See [the implementation boundary](../ARCHITECTURE.en.md) and [the proposed next tests](training.md).
