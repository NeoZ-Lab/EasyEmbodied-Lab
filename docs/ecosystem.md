# EasyEmbodied Lab · Ecosystem and reuse

**Author ZZH** · [简体中文](ecosystem.zh-CN.md) · [Architecture](architecture.md) · [Home](../README.md)

## Decision for the first research environment

We use LeRobot to load data and policies, and LIBERO to test manipulation. The first lesson needs neither. For Panda and piano, adapters call the existing MuJoCo controllers. Before switching controllers, we need a reason to switch and a test that checks whether the new controller reproduces the motion.

You can use every baseline and lesson without AMMA. The [independent experiments](phase4.md) run their own training, simulation and inference code. The workbench reads the results for display.

The first design proposed a model API, trainer, plugin directory and dataset format. The working version leaves those jobs with the existing frameworks. EasyEmbodied Lab selects the experiment, checks that the policy can read the observations and issue valid actions, and records enough to compare runs. Dashed lines in the diagram mark proposed work.

```mermaid
flowchart TD
  UI[EasyEmbodied Lab · CLI / lessons] --> A[Local run and comparison]
  A --> B[First Lab · recorded decisions]
  A --> C[Studio · Panda / Piano]
  A --> D[LeRobot runtime]
  A --> X[External Gymnasium task]
  D --> E[LeRobotDataset / processors]
  D --> F[PreTrainedPolicy / plugins]
  D --> G[LeRobot evaluation]
  G --> H[Gymnasium / hf-libero / robosuite]
  H --> I[MuJoCo]
  C --> I
  A --> J[Decision trace / matched evidence]
  D -. training .-> K[lerobot-train]
  L[AMMA · optional Panda scheduler] --> J
  C --> M[Gymnasium · G1 retry gate]
  M --> N[Stable-Baselines3 PPO]
  S[Fast-RUA / V-JEPA / OpenPI / SmolVLA studies] --> J
  J --> W[Workbench · measurements and lessons]
```

### Which interface owns what

- **Data.** Use [LeRobotDataset v3](https://huggingface.co/docs/lerobot/en/lerobot-dataset-v3) metadata, episode indexing, Parquet and cameras. Keep split lineage, matched fork IDs, censoring and per-decision costs outside model inputs. A report JSON file indexes evidence. It is never a second training corpus.
- **Policies.** Use LeRobot's [out-of-tree policies](https://huggingface.co/docs/lerobot/en/bring_your_own_policies), pretrained loader, preprocessing and postprocessing. The tiny lesson retains the existing `choose(obs)` function. It needs no tensor runtime or plugin installation.
- **Evaluation.** [LeRobot LIBERO evaluation](https://huggingface.co/docs/lerobot/en/libero) owns benchmark rollouts, action processing and the environment success signal. Preserve per-episode results and explicit task IDs. A snapshot experiment in the older runner has different resets and is reported separately.
- **Environments.** New general-purpose RL wrappers should implement [Gymnasium reset and step](https://gymnasium.farama.org/api/env/), separate termination and truncation, and advertise real action and observation spaces. [SB3’s checks](https://stable-baselines3.readthedocs.io/en/master/guide/custom_env.html) apply to compatible RL environments. Two choices at a stored decision are a finite counterfactual table. No synthetic simulator or fake transition is needed there.
- **Execution.** Preserve the native actuator loops. [MuJoCo state](https://mujoco.readthedocs.io/en/stable/programming/simulation.html) alone cannot capture a Python controller, a message delay or model memory. Restore those together for repeated continuations. Compare distinct methods from a common reset whenever prior state cannot be reconstructed.

### Dependency and license inventory

These are repository or artifact-level notices at review time. Recheck each pinned distribution, mesh, dataset and checkpoint before redistributing. A code license does not assign rights to everything loaded by that code.

| Component | Reuse and boundary | Upstream notice |
|---|---|---|
| [LeRobot](https://pypi.org/project/lerobot/0.7.1/) | Dataset, model, processors, rollout, evaluation. Reuse the native ACT policy. The [keyboard study](pianobc.md) fits separate compact baselines | [Apache-2.0](https://github.com/huggingface/lerobot/blob/v0.7.1/LICENSE) |
| [HF LIBERO integration](https://github.com/huggingface/lerobot-libero) and [original LIBERO](https://github.com/Lifelong-Robot-Learning/LIBERO) | Natural-language tasks, BDDL, initial states, cameras, success and control. Keep the HF fork out of the old interpreter | [HF fork MIT](https://github.com/huggingface/lerobot-libero/blob/main/LICENSE) · [Original MIT](https://github.com/Lifelong-Robot-Learning/LIBERO/blob/master/LICENSE) |
| [Gymnasium](https://gymnasium.farama.org/api/env/) and [Stable-Baselines3](https://stable-baselines3.readthedocs.io/en/master/guide/custom_env.html) | Standard environment lifecycle, wrappers, vectorization and [PPO retry training](piano-rl.md). No requirement in the CPU lesson | [Gymnasium MIT](https://github.com/Farama-Foundation/Gymnasium/blob/main/LICENSE) · [SB3 MIT](https://github.com/DLR-RM/stable-baselines3/blob/master/LICENSE) |
| [robosuite](https://robosuite.ai/docs/overview.html) and [MuJoCo](https://github.com/google-deepmind/mujoco) | Robot definitions, controllers and physics. Reuse through LIBERO or the current native bindings. Keep collision and controller parameters fixed | [robosuite MIT](https://github.com/ARISE-Initiative/robosuite/blob/master/LICENSE) · [MuJoCo Apache-2.0](https://github.com/google-deepmind/mujoco/blob/main/LICENSE) |
| [RoboCasa](https://robocasa.ai/docs/introduction/installation.html) | Evaluate long-horizon kitchen transfer later. Use separate assets and the documented robosuite branch. A change of kitchen changes task definitions and scoring | [Code MIT](https://github.com/robocasa/robocasa/blob/main/LICENSE). Audit model and texture sources separately |
| [RoboPianist](https://github.com/kevinzakka/robopianist) and [dm_control](https://github.com/google-deepmind/dm_control) | Candidate independent hand-control benchmark, MIDI tools, reward and task vocabulary. The original G1 rig, finger map, score timing and key-contact evaluation remain distinct | [RoboPianist Apache-2.0](https://github.com/kevinzakka/robopianist/blob/main/LICENSE) · [dm_control Apache-2.0](https://github.com/google-deepmind/dm_control/blob/main/LICENSE). Check music rights |
| [OpenPI](https://github.com/Physical-Intelligence/openpi) | Reuse model-specific transforms and the existing π₀.₅ service. Keep JAX and the patched model environment separate. Compare raw and normalized actions by coordinate frame | [Code Apache-2.0](https://github.com/Physical-Intelligence/openpi/blob/main/LICENSE). Read each weight's terms |
| [Isaac Lab](https://isaac-sim.github.io/IsaacLab/main/index.html) | Later parallel locomotion and humanoid experiments. Validate actuator and reset parity first. Separate Isaac Sim, driver and GPU environment | [BSD-3-Clause and additional notices](https://github.com/isaac-sim/IsaacLab/blob/main/LICENSE). [See the upstream README](https://github.com/isaac-sim/IsaacLab) for third-party and simulator terms |
| [V-JEPA](https://github.com/facebookresearch/vjepa2) and [Fast-RUA](https://github.com/roboterax/Fast-RUA) | Optional teacher and tool selection. Distinguish small state predictors, video encoders, restricted recorded votes and live tool execution | [V-JEPA code, mostly MIT with Apache-2.0 exceptions](https://github.com/facebookresearch/vjepa2#license) · [Fast-RUA code Apache-2.0](https://github.com/roboterax/Fast-RUA/blob/76cde4285fe89b47512dc12028fde914704b1dfa/LICENSE). Weights and datasets stay external |

The upstream cards for [lerobot/libero](https://huggingface.co/datasets/lerobot/libero), [SmolVLA LIBERO](https://huggingface.co/lerobot/smolvla_libero) and the [SmolVLM processor](https://huggingface.co/HuggingFaceTB/SmolVLM2-500M-Video-Instruct) list Apache-2.0. Keep their own identifiers and revisions. The [separate LIBERO asset collection](https://huggingface.co/datasets/lerobot/libero-assets) has no explicit dataset card license at the time of review. It stays external. The project's [attribution policy](../AUTHORS.md) covers original code under MIT and original teaching content and diagrams under CC BY 4.0. The [small project predictor](../panda_lab/README.md) supports the existing CPU exercise. The research update excludes new model weights, upstream assets, credentials and raw training trajectories.

### Compatibility policy

| Process | Tested or selected constraints | Reason for isolation |
|---|---|---|
| Classroom | CPython 3.10+, standard library. Browser report is self-contained | No simulator, GPU, credentials, network or upstream weights |
| Panda and Studio | [Panda pins](../panda_lab/requirements.txt), [Studio pins](../playground/requirements.txt), matching meshes. Baseline CPython 3.12, MuJoCo 3.3.7, NumPy 2.2.6 | Preserve frame numbering, sensor calibration, state restoration and actuator behavior |
| Existing `./lab` | Python 3.10, [MuJoCo 3.2.3 and robosuite 1.4.1](../libero_lab/requirements-sim.txt), original LIBERO and Gym | Keep recorded starts, branch audit and server bindings intact |
| LeRobot and HF LIBERO | Separate Linux Python 3.12 environment. [LeRobot 0.7.1](https://pypi.org/project/lerobot/0.7.1/) with `smolvla,libero,evaluation` and [hf-libero 0.1.6](https://pypi.org/project/hf-libero/0.1.6/), robosuite 1.4.0, Gymnasium 1.4.0, MuJoCo 3.3.7, Torch 2.12.1+cpu. [Exact lock](../easyembodied/requirements-libero-cpu.txt) and [tested commands](lerobot-libero.md) | Both distributions can expose LIBERO modules. LeRobot uses Gymnasium, Hugging Face processors and checkpoint-specific camera names. Do not copy the old Gym space, swap camera axes or apply gripper scaling twice |
| Future integrations | RoboCasa requires its [specified robosuite checkout](https://robocasa.ai/docs/introduction/installation.html). Use separate environments for dm_control / RoboPianist, OpenPI and Isaac Sim | These are design options. No success, performance or installation claim until an actual integration test passes |

The [dataset card](https://huggingface.co/datasets/lerobot/libero) and [LeRobot LIBERO guide](https://huggingface.co/docs/lerobot/en/libero) are the starting points. A dataset sampling rate, environment step rate, action chunk length and inference rate are four different quantities. Apply the checkpoint's rename and normalization exactly once. Keep RGB, state, instruction, action mode, split, seed and reset identity in the run evidence. A single episode is a smoke test, never a benchmark estimate.

### Why this project owns five small things

1. **Teaching.** Link a visible input to the selected action and a measured outcome in both languages. A generic model loader cannot explain an individual veto or disputed vote.
2. **Matched forks.** Run two physical continuations from a common state and prove which information was shared. Aggregate environment success alone cannot identify a rescue or harm.
3. **Scheduling.** [AMMA](amma.md) records the request, cost, age and owner of the final action. The Panda comparison includes no-query and always-query controls. [Piano PPO](piano-rl.md) uses a Gymnasium environment and Stable-Baselines3 during training. Its exported actor runs locally without the trainer.
4. **Anomaly evidence.** Preserve uncensored scores, thresholds, target ticks and missing inputs. Keep the historically clipped feature for reproducing earlier selections. A threshold exceedance does not establish a recoverable failure.
5. **Intervention.** Value a legal alternative against continuing, with the same costs and timing budget. Analysis can see paired outcomes only after choices are locked. These labels cannot enter model inference.

Start with static task bindings, explicit trusted Python selections, native LeRobot evaluation and the original physics loops. Add a new interface only when two working uses require it. New ecosystems can contribute a runner without importing LeRobot into the core.
