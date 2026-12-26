# EasyEmbodied Lab · Architecture

**Author ZZH** · [简体中文](architecture.zh-CN.md) · [Start here](../README.md) · [Model guide and results](model-guide.md) · [Studio guide](studio.md)

To add a grasp rule, first find out what the robot can see when it chooses an action and which controller moves the arm afterward.

Sections 1 and 2 describe the working code and dependencies. Sections 3 and 4 preserve the earlier interface proposal. Section 5 distinguishes completed experiments from hypotheses still to test. The last sections cover reproduction, new tasks and the limits of simulation.

## Repository layout

Run [`./lab`](../lab) and [`./studio`](../studio) from the checkout. You can also call either launcher by its absolute path from another directory. For Python commands such as `python -m easyembodied`, start in the checkout root.

| If you want to change… | Look in |
| --- | --- |
| The offline grasp demo or playlist | [demo/](../demo) and [the video player](../demo/videos.html). The seven films and their previews are in [docs/media/videos/](media/videos). |
| The two-arm tray task or the 3D sets | [CPU experiment](../examples/tray_shift), [simulation guide](tray-shift.md), [scene builders](../tools/films) and [rendering guide](simulation-films.md) |
| [Games](games.md) | [Racers, tools and courses](../easyembodied/games), [shared MuJoCo world](../playground/race) and [live arena and offline replays](../demo/games) |
| The learning path or experiment charts | [learning/](../learning), [studies/](../studies) and [the example configurations](../examples) |
| A teaching rule, a Panda grasp or an intervention analysis | [first_lab/](../first_lab), [panda_lab/](../panda_lab) and [vla_lab/](../vla_lab) |
| Training, evaluation or the comparison workbench | [easyembodied/](../easyembodied). This includes the LeRobot integration. |
| An original LIBERO run | [libero_lab/](../libero_lab) contains the simulator, controller, experiments, reports, [setup script](../libero_lab/setup_sim.sh) and [runtime tests](../libero_lab/test_runtime.py). Use `./lab run`, `./lab report` or `./lab check`. |
| Model installation and inference | [inference/](../inference) and [its installer](../inference/setup_models.sh). The command is still `./lab models`. |
| Interactive simulations and shared data locations | [playground/](../playground) runs Studio. [paths/](../paths) resolves `EMBODIED_DATA` and uses `data/` under the checkout as its default. |
| Documentation, page builders or release checks | [docs/](../docs), [tools/](../tools) and [tools/tests/](../tools/tests) |

Older Studio and OpenPI results identify the source files that produced them. For files affected by the move, the [compatibility check](../paths/legacy.py) recognizes only [specific pairs of old and new file digests](../paths/relocations.json). New runs record the current source. Keep a study’s matching source archive when sharing its measurements.

## Where to start reading

For the offline lessons, start with First Lab. To change how the robot moves, go to the Panda or G1 piano controller. LeRobot and LIBERO handle datasets, policy loading and standard evaluation. AMMA is a separate experiment you can leave out.

Where the older sketches below differ from the implementation, follow the [current framework choices](ecosystem.md).

### How a command starts an experiment

Run `python -m easyembodied`. The [command-line program](../easyembodied/__main__.py) reads a JSON preset and calls the existing runner for that task. Selecting a policy, saving a run, building a report and taking the first lesson require only the Python standard library. No planner or model service is required. See [the commands](experiments.md) and [what we tested](results.md).

| Binding | Controller or model | Decision interface | Limits |
|---|---|---|---|
| [lesson](../easyembodied/lesson.py) | First Lab baselines, stored votes, user `choose` | One decision per recorded grasp, `grasp.choice` | No new physics or model inference. Recordings include the capped ratio |
| [panda](../easyembodied/panda.py) | Native controller, depth rule, State-JEPA, matching vote or [trained value head](intervention.md) | `cup.check` at a task event. Off, monitoring and control have the same choices | One decision before descent. A fresh RUA call requires the separate advisor study |
| [piano](../easyembodied/piano.py) | Expert, score rule, [MLP, GRU, ACT or DAgger student](pianobc.md) | `key.intent5` at 25 Hz before actuator blocking | Right hand over five keys. PD drives joints. Score physical note edges |
| [AMMA study](../easyembodied/amma) | Optional query gate and a local Fast-RUA child | Early advice at tick 60, terminal choice at tick 72 | The [workbench](phase4.md) runs CPU policies and displays recorded advisor receipts separately |
| [Independent studies](phase4.md) | Native Fast-RUA, V-JEPA, SmolVLA, OpenPI or PPO runners | Matched observations, commands, physical branches or training decisions, depending on the study | Run separately, then export read-only bilingual results. AMMA is optional. |
| [libero](../easyembodied/smolvla.py) | [Pretrained SmolVLA](lerobot-libero.md), upstream processors and `eval_policy` | Native Gymnasium wrapper at 20 Hz with a queued seven-dimensional relative action | Separate CPU environment. No local menu policy or recovery in the benchmark |
| [External CartPole](../examples/cartpole.py) | Two local baselines and an external feedback policy | `cart.push` at 50 Hz, native Gymnasium reset and step | Demonstrates extension through an explicit trusted file |

[Task and Run](../easyembodied/config.py) describe the task, robot, simulator, compatible methods, device and settings. Before a run, the program checks whether the policy can get the observations it needs, issue actions the robot understands and keep the controller’s schedule.

The adapter lists the observations available in this configuration. A local policy declares its action port, inputs and update rate. `begin_episode()` clears any memory between trials. LeRobot policies use their native interfaces.

To load a new task, use `--adapter` to point to a file that provides `TASK`. JSON cannot select executable files. The dispatcher doesn’t have to know individual robot models or load weights.

The [run record](../easyembodied/records.py) says what the robot observed, which model or rule decided, which action it chose and how the task ended. It also stores source file hashes and optional time series. Two policies can get the same success rate on different trials. To check a reproduction, compare each trajectory at the same start.

Use the [report](../easyembodied/report.html) for completed runs, [Studio](studio.md) for live interaction and the [gallery](../tools/gallery.py) to index local reports.

The [LeRobot writer](../easyembodied/data.py) saves demonstrations. A separate manifest groups related scores and identifies paired cases. You can reuse these tools with another simulator.

## 1. Trace one decision across three entry points

Start with `shift-447`. A cup moves after the wrist views were captured. The state predictor raises an alert, but both orders of the Fast-RUA menu select the old target. Is the failure in perception, the vote, the rule that accepts the vote, or the grasp itself?

| Question | How to investigate | What you can conclude |
|---|---|---|
| Which action failed? | Open the local [demo/index.html](../demo/index.html), choose shortcut 04 and compare the JEPA-only arm with the combined policy. | The geometric playback redraws poses from the same simulated start. The old target fails, while a fresh measurement succeeds. Eight cases are available for inspection. |
| Would a different rule help across cases? | Run `python -m first_lab --case shift-447`, edit [choose](../first_lab/my_policy.py) and run `python -m first_lab --json`. | All 108 decisions have results for every allowed action. You can evaluate a new choice among them using Python 3.10+ and its standard library. |
| Can I regenerate both outcomes? | Follow the [Panda setup](../panda_lab/README.md) with Python 3.12. Supply compatible local Panda assets or explicitly choose the external download, then run `python -m panda_lab --case shift-447`. | A new CPU MuJoCo simulation computes the observation, applies the rule and executes two continuations. The Panda subset covers 48 decisions. |

The [model guide](model-guide.md) walks through `shift-1`, where a split vote triggers a helpful fallback, and `g1-3`, where geometry vetoes a unanimous recommendation. These comparisons isolate choices at specific snapshots. They do not establish how a policy would perform on unfamiliar tasks.

## 2. What is implemented

### The path from a measurement to a score

1. **Capture the decision state.** In [Panda Lab](../panda_lab/experiment.py), the frozen `protect_progress` plan sets the task. The simulator advances to the pre-grasp decision at frame 72. The controller resolves its recommendation before running either branch. A snapshot preserves the integration state and the bias used by the next control step.
2. **Compute the signal.** The [state predictor](../playground/predict.py) and [finger predictor](../playground/finger_watch.py) predict three ticks ahead. At 25 Hz, scoring is delayed by 120 ms. Only errors with an observed target may affect the choice. A high error can trigger a check without determining the final action.
3. **Resolve the action.** [Panda](../playground/cup_policy.py) checks the actual input against cached votes. A miss or disagreement returns the choice to the threshold. [G1](../playground/finger_policy.py) checks whether an alert occurred and whether the recommended action passes independent geometric constraints. A vote is a proposed action. The local controller executes the accepted skill.
4. **Score the continuation.** At each Panda start the simulator runs `reuse` and `inspect`. G1 records contain `lift`, `hold` and `align`. The full set has `48 × 2 + 60 × 3 = 276` continuations. Each policy selects one continuation per decision. Counting the branches as separate trials would inflate the sample size.

### Source and data boundaries

| Component | Source to read | Runtime and limits |
|---|---|---|
| Browser comparison | [Viewer startup](../demo/src/start.js), [geometry](../demo/src/drawing.js), [comparison](../playground/static/modelroom.js), [JEPA verification](../playground/static/predictor.js) | The standalone HTML embeds the eight examples, two small predictors and group statistics. The browser recomputes the forecasts. It reads Flash plans, Fast-RUA scores and poses from the recording. |
| Policy exercise | [First Lab](../first_lab/README.md), [observation and reference policies](../first_lab/policy.py), [evaluation](../first_lab/evaluation.py) | `Observation` contains `robot`, `ratio`, `gap_mm`, `offset_mm` and two pairs of ballots. The CLI validates the chosen action against the robot's menu. It computes all decisions before reading [outcomes](../first_lab/data/outcomes.json). |
| Panda experiment | [Asset verification](../panda_lab/assets.py), [simulation](../panda_lab/experiment.py), [arm controller](../playground/arm.py), [snapshots](../playground/timeline.py) | Reruns the Panda physics and predictor locally. Reuses matching recorded scores. The G1 episodes in First Lab are available as records only in these small exercises. |
| Force sweep | [Fresh measurements](../panda_lab/explore.py), [portable report](../panda_lab/report.py) | The controller picks an action before either continuation. Sweep 1–9 forces for a seed. Show unmatched cached votes and keep the slider’s post-hoc rule separate from the online decision. |
| LIBERO runner | [Commands](libero.md), [episode execution](../libero_lab/experiment.py), [audit](../libero_lab/audit.py), [report](../libero_lab/report.py) | Record CPU baselines and controlled forks without Studio. Optional GPU models support fresh intervention experiments. VLA, teacher and RUA weights are separate downloads. |
| Interactive Studio | [Launcher](../studio), [server](../playground/server.py), [catalog](../playground/catalog.py), [practice](../playground/practice.py), [paired runs](../playground/paired.py) | FastAPI and WebSockets connect browser controls to CPU simulation. The full service requires a matching `studio-cpu-assets.tar.gz` research archive, about 978 MiB. This separate archive is outside Git and has no public download. See the [Studio guide](studio.md). |
| Research tools | [Branch builder](../playground/model_demo.py), [experiment checks](../playground/proof/check.py), [monitor](../libero_lab/monitor.py), [LIBERO control](../libero_lab/policy.py) | Source for regenerating records and checking experiments. Full experiments require their matching reports, scenes, initial states and separate runtimes. |
| Optional inference | [Fast-RUA](../playground/advisor.py), [VLA](../playground/vla.py) | Live requests are disabled by default. Paths that use upstream models need separate local weights and inference environments. Playback and the three introductory entry points require no upstream model weights. |

**The exercise is a teaching interface.** The evaluator builds `choose(obs)` inputs from [recorded measurements](../first_lab/data/inputs.json). The observation object excludes future frames, outcome labels and case identifiers. The files remain readable by code running on the same machine. An independent evaluation would need a separate evaluator and a held-out dataset. The proposed design below extends this separation to online policies.

## 3. Proposed architecture

The diagram shows the broader AMMA proposal. The [current scheduler](amma.md) handles one choice before a grasp. It can make a prediction on demand or request advice while the arm moves. Online replanning, sharing actuators across tasks and running on hardware still need testing. The directory examples below are from the earlier design.

```mermaid
flowchart TD
  A[Bilingual interface and lessons] --> H[Experiment runner and replay]
  B[CLI and research scripts] --> H
  H --> Q[Pre-decision observations and allowed actions]
  Q --> F[Task plan and skill priors]
  Q --> J[State or visual JEPA]
  Q --> V[Base policy or VLA]
  J --> R[Optional Fast-RUA recommendation]
  F --> R
  J --> G[Validate and select an action]
  V --> G
  R --> G
  G --> S[Robot-specific skills and local control]
  S --> M[MuJoCo and separate LIBERO runtime]
  S -. Future device adapter .-> D[Hardware interface and independent safeguards]
  M --> O[Timestamped sensor observations]
  O --> Q
  Q --> T[Append-only experiment log]
  G --> T
  M --> E[Assess completion and evaluate]
  E --> T
  T --> A
```

**Information available to the policy.** Send only measurements available at decision time, permitted skills, task constraints and remaining budget. The evaluator retains outcomes, fault labels, case identifiers, random seeds, future frames and all-branch summaries. Match cached entries by their sensor inputs, model version, prompt, action order and calibration version. A case ID locates a recording in the viewer.

You can run these components separately. A VLA can propose several continuous actions at once. In the grasp task, Fast-RUA picks one skill from a fixed list. JEPA predicts a future representation. The error becomes available when the corresponding observation arrives. A controller can also work from one sensor alone. Each record should tell you whether a model ran, whether the controller saw its output and whether it affected the action.

**Where to separate responsibilities.** Keep the recorded implementation and checksums available for verification. Introduce an adapter around one existing task and test it on a second before extracting reusable code. The paths below are proposed locations, except for the existing `playground/` directory.

| Proposed location | Responsibility | First use |
|---|---|---|
| `lessons/<id>/{zh,en}.md` | Question, hands-on steps, explanation, counterexample and references | The moving cup |
| `experiments/<id>/manifest.json` | Scene and data versions, frozen splits, methods, budgets, metrics and optional dependencies | 24 pairs of stable and shifted cup conditions for Panda |
| `core/` | Time, observations, allowed actions, policy outputs and events | Read pre-decision inputs from the recorded cases |
| `models/` | Separate adapters for JEPA prediction, RUA selection, VLA actions and Flash plans | Recorded outputs first, then on-demand local inference |
| `tasks/` and `skills/` | Goals and task stages, robot-specific skills and checks | Remeasure, tighten grip, regrasp |
| `backends/` | Simulator drivers, clocks, snapshots, rendering and sensors | Wrap the existing MuJoCo environment and keep LIBERO in a separate process |
| `evaluation/` and `artifacts/` | Scoring, paired summaries, asset index and portable exports | Cross-check a versioned evidence package against existing statistics |
| `playground/` | Studio browser and simulation code | Adapt existing control and replay routes |

## 4. Proposed research interface

The implemented entry point for a new rule is `choose(obs)` in [First Lab](../first_lab/my_policy.py). The Python sketch below extends that idea to timed observations, budgets and execution. Its types are **design examples** and cannot be imported from this repository.

```python
@dataclass(frozen=True)
class DecisionInput:
    tick: int
    sim_time_ns: int
    observations: tuple[Sample, ...]   # time, sensor, values, units, coordinate frame
    allowed: tuple[SkillSpec, ...]     # id, parameter bounds, expiry, cost
    remaining: Budget
    plan: Plan | None
    prediction: Prediction | None     # issued_at, due_at, error, calibration

class Selector(Protocol):
    def select(self, view: DecisionInput) -> Proposal: ...

class Executor(Protocol):
    def validate(self, proposal: Proposal, view: DecisionInput) -> Verdict: ...
    def step(self, command: ValidatedCommand) -> ObservationBatch: ...
```

1. **Align clocks.** Record separate timestamps for sensor sampling, issuing a forecast, its target time, the policy response and the start and end of a skill. Use elapsed physical time to align LIBERO at 20 Hz with tasks that commonly run at 25 Hz. Keep control and rendering rates independent. Discard recommendations for expired observations.
2. **Limit access.** Send serialized copies of permitted fields. Keep simulator objects, future outcomes and target encodings for pending forecasts out of the selector. Isolate third-party policies from evaluation files and answer keys.
3. **Check before executing.** Define preconditions, parameter bounds and timeouts for each action. Record both menu orders, ties, thresholds, veto reasons, fallback actions, the executor and handback conditions. Mark manual interventions separately. Report network failures and human interventions separately from the default automated results.
4. **Keep recommendations and actions distinct.** Record the model's `proposal` and the executed `action`. Only the evaluator writes the `outcome`. Retain action duration, simulated time, inference wall time, call counts, collisions and violations. Generate charts and CSVs from the same events.
5. **Expose supported operations.** Simulation allows snapshots, rewinding and branching from identical states. A standalone replay offers recorded choices only. Future hardware would disable rewind and branching. Replay its logs offline and report physical trials as independent repeated measurements.

The proposed first version links three tables with an opaque `decision_id`. The mapping between identifiers and dataset splits stays hidden from the policy.

| Table | When written | Key fields |
|---|---|---|
| Decision input | When the question is posed | Sensor timestamps, input digest, available actions and order, prediction errors already observed, remaining budget |
| Recommendation and execution | When an action is selected | Model ID and version, input digest, cache provenance, candidate scores, final action, veto or fallback and response time |
| Outcome | After the episode ends | Starting-state group, branch ID, complete-episode success, subgoals, elapsed time, violations and final-state digest |

Version the camera calibration, input units, joint order and coordinate frames as well. Share high-level intent, budget rules and event meanings across robots. Adapt raw observations, control periods, thresholds and local skills for each robot. A reading of 1× marks the local threshold. The corresponding failure probability can differ across robots.

## 5. Recorded evidence and proposed experiments

**When is a new observation worth its cost, and when should a robot reject a recommendation?** The cup data can test which stored action a rule would select. Evaluating a new prediction model or a new sensor requires additional measurements and validation. A threshold or geometry rule is a useful baseline for both studies.

### Start with the counterexamples

| Recorded simulation | What happened | What to investigate |
|---|---|---|
| Panda, 24 shifted-cup episodes | JEPA off succeeded in 17/24, the combined policy in 23/24 and JEPA alone in 24/24. In 23 episodes the two Fast-RUA menu orders disagreed, so the combined policy fell back to the threshold. | Compare hiding and supplying the error. How much comes from model selection, disagreement triggering fallback or the threshold alone? |
| Panda, 24 stable-cup episodes with the same seeds | All three policies succeeded in 24/24. | How often was a fresh measurement unnecessary? Can interventions stay infrequent in harder, unseen layouts? |
| G1, 60 cup-grasp episodes | Five conditions for each of 12 physical starts. The combined policy, geometry alone and JEPA alone all succeeded in 60/60. The combined policy chose exactly the same actions as geometry alone and took about 1.25 s less simulated time on average than JEPA alone. | Under occlusion, sensor noise or changes in cup shape, when does geometry become unreliable? Do images or predictions add information? |
| LIBERO grasping, 72 development episodes | Continuing the original policy succeeded in 49/72. With an unrestricted budget, P3 on the fixed menu succeeded in 38/72. It saved 6 baseline failures and turned 17 baseline successes into failures. These development cases have already informed the design. | When should the robot keep going? Can a recovery policy prevent more failures while causing fewer new ones? |

The [model guide](model-guide.md) defines the policies and the direction of each comparison. Simulation times exclude model loading, scoring and network waits. The separate [VLA analysis](../vla_lab/README.md) covers 72 LIBERO development episodes and 143 policy–budget combinations (13 policies × 11 budgets). Its development data has already informed policy choices. The G1 set has 12 physical starts. Neither collection supports a claim of independent validation on unseen robots.

### Proposed experiment design

- **Establish the baselines first.** Compare the original action, always checking, a geometry or observation-age rule, JEPA alone, RUA alone, the combination, and the combination with only the JEPA error hidden from the RUA prompt. Train a small classifier or logistic regression on the same inputs before deciding whether to add a larger VLA.
- **Report two ways of removing JEPA.** Hiding the error only in the prompt tests whether RUA uses that input. Removing the trigger and fallback as well measures the whole decision mechanism. A gain in the second experiment cannot establish that the language model understands the physics.
- **Match inputs and budgets.** Keep images, camera times, action meanings, geometry checks and call limits fixed. Log order, ties, skips, timeouts and refusals. Charge separately for each measurement, extra action and model request. In navigation, compare an immediate detour with two equal-duration turns. One ignores range readings and one uses them. This separates the value of a new observation from extra time.
- **Freeze the splits.** Keep clean conditions, disturbances, menu variants and all branches from one physical start in the same group. Choose rules on development data, then evaluate on new tasks, layouts and independent starts. Keep locked validation sets out of the tuning loop.
- **Pair the primary results.** Count one result per physical starting state, condition and method. Net improvement is `(B-only successes − A-only successes) / number of pairs`. Report the time difference on joint successes, a fixed failure penalty across all tasks, harm on clean runs, extra actions and model costs. Resample by task and physical start to estimate intervals. Report unseen tasks separately from new seeds on familiar tasks.
- **Include failures.** Declare how examples were selected. Show a helpful intervention, an unchanged decision, a veto and a mistaken consensus. Preserve the input, policy version, action and final state. Check the entire group and a frozen test set before claiming a net improvement.

One proposed study holds the G1 finger predictor and geometry rules fixed while changing overhead measurement quality. Start with controlled error or missing readings. Glass reflections would require an appropriate sensor model or collected data. Geometric segmentation alone cannot establish robustness to those effects. If additional information brings no benefit, report where the cheaper method suffices.

## 6. Reproducibility and dataset boundaries

### Checks supported by the repository

| Check | How to run it | What it verifies |
|---|---|---|
| Recorded decision | `python -m first_lab --case shift-447` | Both ballots, the chosen action and the result of each allowed continuation. |
| Paired outcomes | `python -m first_lab --json` | Grouped decisions, wins, losses and time saved on joint successes. Each row uses `mixed` as its reference. |
| VLA intervention budget | Open [vla_lab/analysis.html](../vla_lab/analysis.html) locally or run `python vla_lab/check.py`. | Checks the stored evaluation tables without launching Studio or running upstream models. |
| Panda physics | After [installation](../panda_lab/README.md), run `python -m panda_lab --all --workers 4`. | Regenerates 96 continuations from 48 Panda decisions. Check both successes and failures against reference outcomes and timing. |
| Full Studio | With a matching asset archive, follow the [Studio setup](studio.md), then run `./studio doctor --live` and `./studio test`. | Checks local assets and the service, then runs simulator tests. These commands depend on the external archive. |

**Pair by starting state.** Both Panda conditions share 24 starts. The G1 set reuses 12 starts across five conditions. Keep all conditions and branches of a start together when forming splits. To check the sign of a comparison, take `shift-447`. The `jepa` row wins once against `mixed` in First Lab. The viewer reports one loss for B against a JEPA-only A across the shifted group. Both statements refer to the same pair.

### Proposed checks for extensions

- Shuffle outcome rows or substitute a second outcome file after choices are frozen. Assert that choices stay identical. Reject a policy output outside its current menu.
- Record versions of the environment, sensors, thresholds, model weights, input builder and allowed actions. Invalidate a cached decision whenever its evidence or interpretation changes.
- Keep CPU replay checks separate from optional inference checks. Record time, peak memory and the number of actual model calls. A cache lookup costs no model call.
- Render both languages from the same case. Check identifiers, values, units and decisions before and after switching languages. Preserve the original model prompt alongside any translation.
- List the source, version, size, digest, required runtime and reuse terms for each optional asset. Keep local environments, caches, model weights and personal trajectories separate from source. See [credits](../AUTHORS.md).

## 7. Extensions and limits

The following are possible experiments for the simulated tasks in Studio. Each row identifies a confounder to control or an outcome to measure.

| Current simulation | Proposed experiment | Metrics and potential confounders |
|---|---|---|
| Grasp and handback | Keep one menu and remove images, gripper measurements and prediction error one at a time. | Full-episode success, harm, extra steps and sensitivity to option order |
| Drawers, doors and buttons | Distinguish contact from completing the required movement. Test unseen layouts. | Final travel, false presses and repeated actions. Keep ground-truth goal state out of skill selection. |
| Go2 navigation | Decide when to look again after a new obstacle appears or the map becomes stale. | Arrival, collisions, falls, distance and pauses. Include an equal-duration turn as a control. |
| G1 approach and cart handling | Freeze the high-level rule transferred from Go2. Separate stance errors from manipulation failures. | Balance, button travel, cart parking error and falls. Account for differences in gait. |
| Continuous household tasks | Open the cabinet, take the cup, set it down, close the door and leave without resetting. Repair only lost subgoals. | Final state, previously completed goals disturbed, repeated work and elapsed time |
| Piano | After a missed note, retry or rejoin the beat. Compare fixed hand positions with moving along the keyboard. | Whole-piece note F1, extra presses, timing error and time to the next correct onset |

### Physical robots

Hardware transfer is a research direction. The repository runs simulations and offline checks only. A proposed first step is reading device logs to test timestamp alignment, sensor units, coordinate frames and observation expiry. A later shadow mode could compare recommendations with an independent operator’s actions while keeping the actuator interface disconnected. Device-specific safeguards and physical validation fall outside these experiments. Physical trials cannot assume rewindable state, perfect segmentation or exactly repeated initial conditions.
