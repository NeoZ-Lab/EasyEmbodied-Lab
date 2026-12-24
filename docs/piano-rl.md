# G1 · Retry or release?

**Author ZZH** · [简体中文](piano-rl.zh-CN.md) · [G1 imitation](pianobc.md) · [Workbench](phase4.md)

The key is up. Did the finger miss, or did the note already sound? The frozen GRU-17 wants to press again. A retry can catch a note after a brief jam, but it can also play the same note twice.

We keep GRU-17 fixed and train a small PPO policy to decide when to cancel that retry. You can run this experiment without AMMA or an online service.

## Reproduce

Use the existing [G1 setup](piano-setup.md) and the `run` directory from [BC training](pianobc.md). The loader requires the saved family plan and frozen student in `runs/` and `compact/`. No new target sequences or audio are generated. Run from the repository root with Python 3.12. The initial package installation uses the Python package index. The remaining steps use local assets. In an existing compatible environment replace the installation with your own trusted wheel if needed.

```bash
export CUDA_VISIBLE_DEVICES="" OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
py="$EMBODIED_DATA/lab-platform/lerobot-venv/bin/python"
sandbox=$(mktemp -d "$EMBODIED_DATA/piano-ppo.XXXXXXXX")
export TMPDIR="$sandbox" XDG_CACHE_HOME="$sandbox/cache" UV_CACHE_DIR="$sandbox/cache/uv"
export HF_HUB_OFFLINE=1 CUBLAS_WORKSPACE_CONFIG=:4096:8
export PYTHONPATH="$sandbox/lib"
uv pip install --no-deps --only-binary=:all: --python "$py" --target "$sandbox/lib" stable-baselines3==2.9.2
"$py" -B -c 'import stable_baselines3, gymnasium, torch, mujoco, numpy, cloudpickle'

out="$sandbox/study"
"$py" -B -m easyembodied.piano_rl register --base "$run" --out "$out" --workers 8
"$py" -B -m easyembodied.piano_rl fit --base "$run" --out "$out" --device cpu
"$py" -B -m easyembodied.piano_rl evaluate --base "$run" --out "$out" --workers 8
"$py" -B -m easyembodied.piano_rl verify --base "$run" --out "$out" --workers 4
```

The reference environment used NumPy 2.2.6, MuJoCo 3.3.7, Gymnasium 1.4.0, Stable-Baselines3 2.9.2 and cloudpickle 3.1.3. The published CPU environment provides PyTorch 2.12.1. Only the optional training module needs Stable-Baselines3 and PyTorch. For a short workflow check use `--smoke --updates 1` at registration in a separate directory. This uses one PPO seed, 512 training decisions and two families for each evaluation split. Reserve that check for development. The measured study used the full fixed budget.

For CUDA training, set `PPO_GPU` to **one available device** and `PPO_PYTHON` to a separate matching interpreter with CUDA PyTorch. Replace just the `fit` command above. The runner requires at least 4 GiB of available memory and caps PyTorch allocations at 2 GiB. Driver and context memory are additional. We used PyTorch 2.9.1+cu128 on a shared A800. A small MLP can run more efficiently on CPU. Most work here is MuJoCo simulation on CPU. No speedup is assumed.

```bash
CUDA_VISIBLE_DEVICES="${PPO_GPU:?}" "${PPO_PYTHON:?}" -B -m easyembodied.piano_rl fit \
  --base "$run" --out "$out" --device cuda
```

Add `--physics` to `verify` to rerun each original scoring episode and compare every control boundary, command and physical endpoint, excluding timers. The default verifier recomputes every actor command and reported score from saved sensor traces. It also checks source files, group ownership, reward logs, clock alignment, suppressions and matched starts. Changing the hardware, solver, PyTorch version or degree of parallelism can change a training result. The verifier compares recorded actor probabilities exactly. Use the same NumPy and BLAS configuration if a different machine reports numerical drift.

## Inspect the policy

```bash
"$py" -B -m easyembodied.workbench --piano "$run" --ppo "$out/actors" --port 7877
```

Open `http://127.0.0.1:7877/#piano`. Compare a PPO seed with the fixed GRU-17. In the first workbench preset, switch between dropping one command at offset +2 and blocking the initial two frames of the fifth key slot. With eight ticks per slot, seed 17 suppresses a duplicate on frame 67 in the first case and permits a retry on frame 65 in the second. In the dropped-command preset the measured F1 changes from 0.9697 to 1.0. With a two-frame block both score 1.0. These are teaching examples. The workbench runs new physical episodes. Its timeline then replays the completed motion.

The [custom policy](../examples/piano_rl.py) also works through `python -B -m easyembodied piano --methods auto,retry --policy examples/piano_rl.py --json`. Export `PIANO_BC_MODEL="$run/compact/gru-17/selected"` and `PIANO_RL_ACTOR="$out/actors/ppo-17.json"` in that shell. The default task includes clean cases and onset jams. Use the workbench to remove a later command. [Policy code](../easyembodied/piano_rl/policy.py) · [Tests](../easyembodied/tests/test_piano_rl.py).

## What is learned

1. The frozen GRU receives the original 32 features and generates five requests at 25 Hz. The G1 standing and finger PD controller still owns execution. Every override changes at most one requested key. The next observation contains the request that was actually submitted. The execution layer may suppress it.
2. The first eligible decision per slot requires three signals for the current key. The previous request was active, the key has returned above its release position, and the GRU proposes pressing again. Key state comes from measured angle with 0.036 rad activation and 0.018 rad release hysteresis. No fault label, private contact match, future frame, actor seed or outcome enters the policy.
3. A two-layer 16-unit tanh actor reads the observed edge in this slot, slot age, period, key position and speed, next-key repetition and GRU confidence. It chooses **keep** or **release for the rest of this slot**. The decision expires on the next slot. The actor cannot trigger a press the GRU never proposed. It can prevent repeated commands. Its exported two-way softmax is separate from the GRU press probabilities.
4. Each [Gymnasium step](../easyembodied/piano_rl/environment.py) advances the actual simulator to the next opportunity or episode end. The decision interval varies. A transition rewards new matched onsets after the decision within its slot (+1), charges new unmatched onsets (−1), timing error (−0.25 per second), each changed request (−0.001) and a fall (−2). Scoring taps the simulator after the action. Discount 0.95 is per opportunity. The training reward is an approximation to whole-episode quality. Final F1 uses actual physical edges and the original ±2-tick matching window.
5. The [trainer](../easyembodied/piano_rl/train.py) uses online PPO, eight parallel environments, 12 rollouts of 512 opportunities per seed, six epochs per rollout, batch 128, learning rate 0.003, GAE 0.85, clipping 0.2 and entropy coefficient 0.01. The final update at each seed (17, 41, 83) is exported. No selection on validation or test. Each export is checked against the SB3 actor on 512 real observations.

## Paired protocol

Only the 72 training families supply updates. A shuffled cycle visits every parent before repeating. Training uses six or ten ticks per slot. Each episode shuffles four clean slots, six onset blocks (1, 2 or 4 ticks), and six isolated dropped commands (+1 or +2 ticks). The 24 validation families supply only a frozen mixed-condition check.

The primary check uses 24 previously studied holdout families, four periods (6, 8, 10, 12 ticks) and four conditions at fixed starts. Onsets may be blocked for 1, 2, 3 and 5 ticks. The dropped-command panel suppresses one command per selected slot at offsets +1 or +2. Mixed combines 1- and 5-tick jams with +1 and +3 losses. Four slots per episode are selected in advance at positions 3, 6, 10 and 14. The unchanged condition remains intact. These perturbations test earlier families under new conditions. Claims of generalization to new families need independent data.

The frozen GRU baseline always keeps its request. The age rule cancels at age two or later. The contact rule cancels after an observed edge or beyond the scoring window. All three gates and PPO receive the same decision opportunities. The original rule expert is a separate controller with its own feedback loop. Pool the three PPO seeds within families before resampling the 24 families, 5,000 draws. Episode-level increases and losses are counted once per seed.

## Measurements

These are silent, five-key contact simulations. A pass requires F1 ≥ 0.90 and no fall. Each seed saw all 72 training families across 512 complete episodes and 6,144 decisions. The three GPU runs took 606 seconds in total. Peak allocated PyTorch memory was 65.18 MiB, excluding driver and CUDA context. The 1,536 NumPy export probes had zero changed actions and maximum absolute probability drift of 1.20 × 10⁻⁷.

| PPO seed | Mean reward, first → last rollout | Updates | Validation passed | Validation F1 |
|---|---|---|---|---|
| 17 | −0.0952 → 0.3242 | 12 | 23/24 | 0.96262 |
| 41 | −0.0951 → 0.3224 | 12 | 23/24 | 0.96262 |
| 83 | −0.0953 → 0.3223 | 12 | 23/24 | 0.96262 |

The frozen GRU passed 20 of 24 mixed validation cases (F1 0.90916). The time and contact rules both passed 23. One useful failure is `validation-09-s8-mixed`, where all three actors scored 0.875. Following a five-tick block earlier in the episode, the command at frame 107 was dropped. On frame 108 the GRU stopped asking. On frame 109 the renewed request made an extra physical contact. The gate missed this opportunity because its eligibility check requires a request in the immediately preceding frame. More PPO training on this same gate cannot change that condition.

### Main stress check

**The learned policy tied the contact rule.** For all 1,152 matched comparisons across three seeds, the proposed requests submitted to the actuator, the commands delivered and the physical endpoints matched the contact rule. The gate improved over always keeping the GRU request, largely on dropped commands. The original expert scored higher on onset blocks and clean runs.

| Method | Passed | Mean F1 | Clean | Jam | Drop | Mixed | CPU p95, ms |
|---|---|---|---|---|---|---|---|
| Original expert | 288/384 | 0.93460 | 1.00000 | 0.93333 | 0.88889 | 0.91619 | 0.009 |
| Frozen GRU | 279/384 | 0.93034 | 0.99935 | 0.92244 | 0.88344 | 0.91614 | 0.194 |
| GRU + age rule | 380/384 | 0.97198 | 0.99935 | 0.92244 | 0.99966 | 0.96646 | 0.222 |
| GRU + contact rule | 380/384 | 0.97215 | 0.99935 | 0.92244 | 1.00000 | 0.96682 | 0.216 |
| GRU + PPO, each seed | 380/384 | 0.97215 | 0.99935 | 0.92244 | 1.00000 | 0.96682 | 0.217 |

PPO raised F1 over GRU by 0.04181 (paired family 95% bootstrap interval 0.04091–0.04276). Each seed had 1,121 opportunities. The actor kept 578 and released 543, changing 936 requested ticks. The 191 episodes with different delivered commands all improved on F1. It rescued 101 of 105 failed episodes without turning a pass into a failure. Zero releases on 4,992 unperturbed slots is a limited false-intervention check. The fixed disturbance schedule leaves many easy slots with no decision opportunity.

The p95 column measures the controller call on each scored frame, pooling PPO seeds. A frame with a PPO decision took 0.287 ms at p95 including the GRU. All 176,256 scored PPO frames stayed below 40 ms on this host. Simulation and display time are excluded. There were no falls or stuck keys in this panel. Peak torso tilt was 1.51°. The expert had lower mean onset error and release error (2.81 ms and 20.60 ms) than PPO (3.11 ms and 42.21 ms).

Four cases still failed at the slow 12-tick period with long blocks. In `test-01-s12-jam` the actor allowed a retry at age one. The blocks in two slots ended at ages three and five, producing late, unmatched contacts. With one decision per slot the actor could no longer cancel after the two-tick window. The expert stopped sooner and scored 0.9333 against PPO's 0.8750. A useful next control is a second observed opportunity at the deadline, paired against a simple timeout rule on fresh families.

### Timing diagnostic

The main panel often allows the time since onset to distinguish the two faults. A separate registered check **held the decision time fixed**. At the sixth slot (eight frames per slot) we either blocked the first two commands or dropped the second after a measured contact. All 48 cases first offered the decision at age two. This diagnostic reuses the original 24 holdout families.

| Method | Releases after jam | Releases after drop | Jam F1 | Drop F1 | Mean F1 |
|---|---|---|---|---|---|
| Frozen GRU | 0/24 | 0/24 | 0.99874 | 0.96479 | 0.98176 |
| Age rule | 24/24 | 24/24 | 0.96522 | 0.99747 | 0.98135 |
| Contact rule | 0/24 | 24/24 | 0.99874 | 0.99747 | 0.99811 |
| PPO | 0/72 | 72/72 | 0.99874 | 0.99747 | 0.99811 |
| PPO, edge input masked | 72/72 | 72/72 | 0.96522 | 0.99747 | 0.98135 |

Replacing just the actor's contact-history input with zero at inference hurt retries in this diagnostic. The GRU, sensor stream, thresholds and six other PPO inputs remained available. Zero is an unseen midpoint between the training values −1 and +1. This measures sensitivity to that input, with no retraining. The scores provide no evidence of an advantage over the simple contact rule. Every method passed every diagnostic case at the 0.90 threshold, so F1 and actual edits carry more information here.

## Audit or share locally

The three panels contain 168 validation, 2,688 main and 480 timing episodes (603,456 control ticks). `plan.json` binds the family split, parent, training code and schedule before training. `freeze.json` binds the rollout logs, exact actors and port checks. `evaluation.json` binds the scoring code and diagnostic before assessment. Under `validation/`, `test/` and `deferred/` each compressed file retains the observations, proposed and delivered actions, decision reasons, timers and outcomes for every paired controller. `summary.json` and `card.json` provide derived reports. The digest checks detect drift against a trusted record. They do not establish who made an archive.

The optional training audit feeds the **logged actions** back into new Gymnasium and MuJoCo environments. It checks each training family, reward component, transition reward, episode boundary and total step count. This does not rerun gradient updates. The second and third commands package a NumPy verification subset and separate private evidence. Both archives use explicit file lists and refuse to overwrite existing files.

```bash
"$py" -B -m easyembodied.piano_rl.replay --base "$run" --out "$out" --workers 4
"$py" -B -m easyembodied.piano_rl.bundle "$sandbox/piano-rl-source.zip"
"$py" -B -m easyembodied.piano_rl.bundle "$sandbox/piano-rl-evidence.zip" --base "$run" --out "$out"
```

Only extract trusted archives. Unpack both into a fresh directory, enter it, and run `python -B -m unittest discover -s easyembodied/tests` and `python -B -m easyembodied.piano_rl verify --base base --out study --workers 4`. The evidence contains the frozen student, actor weights, task plan and logs. Keep those files local pending separate review. It excludes the third-party simulation assets. A full installation is required for `--physics` and for training.
