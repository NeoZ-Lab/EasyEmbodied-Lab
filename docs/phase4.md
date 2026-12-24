# EasyEmbodied Lab · Compare a policy with an alternative

**Author ZZH** · [简体中文](phase4.zh-CN.md) · [Home](../README.md) · [Architecture](../ARCHITECTURE.en.md)

A press request can reach a blocked key. A prediction can arrive after the grasp. Look at **what the policy saw, what it requested, what the controller applied and what happened next**. The workbench keeps those stages separate.

## Start with the public charts

Extract the repository and open [`studies/index.html`](../studies/index.html) in your browser. This page uses the [published summary](../studies/summary.json). The 13 study groups cover 38 tables, including the eight independent GPU studies below. Click a bar to set the reference. Fractions with different denominators are compared as rates. Differences use the displayed precision.

1. In **SmolVLA · one frame, different inputs**, compare **Black front** and **Black wrist**. Switch between the first command and the first ten. A change of gripper sign describes a proposal. The separate LIBERO runs measure task success.
2. In **Fast-RUA · Calibration**, change the metric from immediate checks to success. Compare the fitted JEPA rule with the drift-prompt mean. They reach 120/120 with different costs.
3. In **G1 · PPO**, compare the frozen GRU to the contact and timeout rule before comparing it to PPO. The PPO count pools three seeds on the same 384 conditions.

To serve only these tables, run `python3 -B -S -m easyembodied.workbench --study studies/summary.json`. Add `--export result.html` to generate a fresh standalone file instead. No simulator, GPU or API key is required. These charts do not run inference or expose episode-level data. The public checkout contains the source and protocols for new experiments. The trained policy bundles, independent evidence ZIPs, raw captures, full Studio assets and private API records referenced below are separate local artifacts. Generate them only when you have the corresponding dependencies and permissions.

## Start at the right level

- **Python only.** The first command uses the standard library and recorded outcomes. Change [one policy](../examples/recheck.py) and compare decisions. It does no model inference.
- **Physics and trained policies.** With your local assets and trained weights the workbench runs fresh closed-loop MuJoCo pairs on CPU. Press Play or drag the timeline to revisit that completed simulation.
- **Explore a completed study.** Open its exported HTML in a browser. The workbench export provides recorded examples and sensor diagrams. The separate GPU lessons let you change the evidence you are looking at. No model calls or network credentials are needed to explore recorded results.

```bash
python3 -B -S -m easyembodied lesson --methods base,mixed --policy examples/recheck.py
```

## Run the workbench

Choose one or both tasks. Use the Python 3.12 [LeRobot CPU environment](lerobot-libero.md) with installed task assets. Follow [G1 training](pianobc.md) to obtain `run` containing `compact/` and optionally `act/` and `dagger/`. Follow [Panda training](intervention.md) to obtain `root` containing `fit/`. Alternatively use a verified local [policy bundle](#portability). No third-party weights or task assets ship with the code. Omit any unused task argument. Refer to [Panda setup](../panda_lab/README.md) and [G1 setup](piano-setup.md).

```bash
learn="$EMBODIED_DATA/lab-platform/lerobot-venv/bin/python"
export CUDA_VISIBLE_DEVICES="" OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
"$learn" -B -m easyembodied.workbench --piano "$run" --panda "$root/fit" --port 7877
```

Open G1 `http://127.0.0.1:7877/#piano` or Panda `http://127.0.0.1:7877/#panda`. For a remote machine, run the following on your laptop with your own SSH address. The service binds only to the server's loopback interface. Append `?lang=zh` **before** the hash to open Chinese. Optional local Studio geometry enables 3D. Without it the diagrams use the measured poses.

```bash
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:7877:127.0.0.1:7877 USER@SERVER
```

### Four experiments to try

1. **Trace a missed note.** Start with GRU versus persistent retry. For the selected seed 17 model the first different requests appear on tick 38 and the first different contacts on tick 62. Both hit 15/16 targets. The extra late strike changes F1 from 0.9677 to 0.9375. Change the blocked note and the training seed. With ACT, distinguish a new two-command decision from the queue read. Mute feedback on lane A to mask physical inputs.
2. **Inspect a regression.** In Repeated note `#piano/repeat` a release rule helped. In Second phrase `#piano/other` it created a duplicate onset. In Failure case `#panda/failure` the learned joint decision failed where the original threshold succeeded. These are selected examples. Use the full tables for performance.
3. **Watch a request change the action.** With [AMMA files](amma.md), try Adaptive call `#panda/gate` or a saved plan `#panda/planned`. On layout 6040 with a 0.56 N pulse our displacement head requested a rescan. The Qwen plan selected a fresh State-JEPA calculation, the learned pair head reversed the decision and both branches succeeded. The saved DeepSeek and empirical tables made the same choice. Switch methods, inspect the input panel and save JSON. Stored plans make no network calls. Each interactive pair has a fresh single allowance. The batch comparison enforces the four-case budget.
4. **Should a retry still go through?** Add `--ppo "$base/piano-rl/actors"` after the [PPO study](piano-rl.md). Compare `#piano/dropped` at tick 67 with `#piano/blocked` at tick 65. Inspect the release probability and the first changed actuator command. Keep PPO on A. Try fixed GRU-17, clock only and contact plus clock on B. The seed changes the actor while the base stays fixed.

## Read the experiments separately

Each link has its own commands, dependencies, measurements and limitations. The independent GPU experiments have no dependency on the AMMA scheduler.

| Entry | What was run | Main result and scope |
|---|---|---|
| [G1 imitation](pianobc.md) | GRU, MLP, score-only GRU, LeRobot ACT and a DAgger round | 10,560 held-out episodes from 24 score families. Main F1 for expert, MLP, GRU, ACT and DAgger was 0.98925. One hand and five press requests. PD still drives the fingers. |
| [G1 PPO](piano-rl.md) | GPU training on 1,536 MuJoCo episodes. The actor gates retries from a frozen GRU. | 380/384 passes per seed vs 279 for GRU-17. Contact plus clock matched the learned actions in all 1,152 pairs. These families had already been inspected in the imitation study. |
| [Panda intervention](intervention.md) | Predict the value of checking again from paired outcomes | Joint model 216/216 at familiar forces and 189/192 at other forces. A calibrated threshold achieved 192/192 on the latter. Same workcell. |
| [Fast-RUA](rua-study.md) | Four kinds of prompt evidence, two candidate orders, 36 paired cases | Strict agreement with reuse fallback gave 24/36 across conditions. Order sensitivity matters. The choice is made at a single decision point. |
| [Fast-RUA calibration](rua-calibration.md) | Fit on 36 cases, then test on 120 new starts. Inspect `#study/rua_cal`. | With surface drift, the fitted model needed 92 checks for 120 successes. A calibrated JEPA threshold needed 58. Other inputs collapsed to always checking. |
| [V-JEPA 2.1](jepa-study.md) | Frozen video representations plus a learned risk head | Four early frames led to 362/384 successes. Repeating one frame gave 327. A pixel baseline reached 374. |
| [V-JEPA forecast](jepa-forecast.md) | Guess the visible surface displacement over 480 ms in `#study/forecast`. | 320 held-out cases. Four-frame representation error averaged 3.22 mm vs 2.60 mm for pixels. This measures a learned readout, with no grasp execution. |
| [SmolVLA](vla-study.md) | 36 LIBERO runs with 5, 10 or 25 commands per plan | 8/12 for each setting. Inspect Object and Goal for opposite effects. All fresh calls exceeded the 50 ms control period. |
| [SmolVLA inputs](vla-inputs.md) | 216 GPU predictions on 24 frames. Recompute a pair with [live CPU inference](vla-live.md). | Masking the wrist changed 89/240 gripper signs in the first ten commands. No predicted commands were executed in this test. CPU and GPU noise can differ. |
| [OpenPI](pi-study.md) | Two checkpoints on six starts with and without a temporary front-camera interruption | π0.5 10/12 and π0.5-JEPA 12/12. Two gains at the same reset index. Different checkpoints preclude attributing this to one component. |
| [AMMA](amma.md) | Adaptive scheduling, Fast-RUA deadlines and a separate Qwen/DeepSeek test | The primary selector spent 95/624 JEPA calls, with 623 successes, matching local control. No clear net gain. Both endpoint families missed all eight live deadlines. |

## Open just one study

An evidence ZIP with the lab layout includes **`OPEN.html`**. Unpack it first. Open that file for the measured table, then follow its link to the local interactive page. To audit the numbers, merge the matching source ZIP into the same new folder. Read `START.md` and inspect the code before running the commands. Local review does not authorize redistribution of models or observations.

If you have already generated cards, set `base` to the parent of the experiment folders. This example builds the Fast-RUA calibration lesson using only the standard library. It never loads the Panda or G1 assets, AMMA or any checkpoint. Omit `--export` to serve the results locally. With `--only` choose any subset of `jepa forecast rua_lab rua_cal vla vla_inputs pi piano_rl`. An omitted page still leaves the recorded tables available.

```bash
new=$(mktemp -d "$base/compare.XXXXXXXX")
python3 -B -S -m easyembodied.workbench.evidence --root "$base" \
  --only rua_cal --lessons --out "$new/study.json"
python3 -B -S -m easyembodied.workbench --study "$new/study.json" --export "$new/index.html"
```

For local sharing, first run the selected study's native source and evidence exporters. [The packaging command](../easyembodied/workbench/study_packs.py) expects trusted ZIPs in the corresponding experiment folder and a fresh output path. It preserves native file names and manifests, adds bilingual directions and writes a checksum index. By default it packs source only. `--with-evidence` also creates a separate evidence ZIP and the `OPEN.html` lesson. The command never uploads anything or reruns the models.

```bash
python3 -B -S -m easyembodied.workbench.study_packs --root "$base" \
  --only rua_cal --out "$new/source"
python3 -B -S -m easyembodied.workbench.study_packs --root "$base" \
  --only rua_cal --with-evidence --out "$new/paired"
```

## Assemble a local report

The [evidence builder](../easyembodied/workbench/evidence.py) reads completed experiments under `base`. Supported folders are `piano`, `piano-rl`, `panda/{v1,coverage}`, `amma/{cpu,rua,planning,sensitivity}`, `jepa`, `jepa-forecast`, `rua-study`, `rua-calibration`, `vla`, `vla-inputs` and `pi5`. The builder skips absent studies. Point `--matched` directly to a matched-allocation summary. Each optional GPU study supplies a bilingual `card.json`. Only include trusted self-contained pages with `--lessons`.

After producing the experiment data, these optional commands add four interactive pages. The first, second and fourth accept `--verify` to compare with an existing file. For the third use a new output filename when comparing with an earlier export. The OpenPI viewer reads `pi-study-evidence.zip` in its study folder. The PPO viewer shows recorded retries and the effect of hiding contact at a fixed decision time.

```bash
"$learn" -B -m easyembodied.workbench.forecast --reference "$base/jepa" --study "$base/jepa-forecast"
"$learn" -B -m easyembodied.workbench.pi_view --study "$base/pi5"
python3 -B -S -m easyembodied.workbench.rua_fit \
  --study "$base/rua-calibration/run" --dev "$base/rua-study/run" \
  --out "$base/rua-calibration/index.html"
python3 -B -S -m easyembodied.workbench.retry_view --study "$base/piano-rl"
```

Assemble a fresh report. Omit arguments for missing studies. A saved plan requires the matching gate and arm models. The PPO actors expect the original GRU-17. The `--vla` option requires the [local snapshots and saved frames](vla-live.md). It enables the separate `/live-vla.html?frame=1` page. Inference starts only when requested, with no API access. For a lighter server omit `--vla`.

```bash
python3 -B -S -m easyembodied.workbench.evidence --root "$base" \
  --matched "$base/amma/matched/summary.json" --lessons --out "$base/reports/study.json"

args=(--piano "$base/piano" --panda "$base/panda/v1/fit"
      --gate "$base/amma/cpu/gate.json" --plan "$base/amma/planning/frozen.json"
      --ppo "$base/piano-rl/actors"
      --study "$base/reports/study.json")
"$learn" -B -m easyembodied.workbench "${args[@]}" --export "$base/reports/EasyEmbodied-Lab.html"
"$learn" -B -m easyembodied.workbench "${args[@]}" --vla "$base/vla-inputs" --port 7877
```

The workbench reads a fixed set of local pages and model files. It accepts task choices through the browser. No path, Python source, model URL or credential is accepted from a browser. A saved example is the result of a completed run. The **Evidence** tab reads the frozen study, independently of interactive runs. Times and outcomes are measured data. The simple per-episode utility in the UI excludes scheduler charges. Use the study for net utility.

The HTML export includes up to nine paired recordings. Keep the eight optional lesson files in the same directory for navigation. No server or credentials are needed there. For local downloads the Python server accepts `--packages DIR`. Prepare a trusted `packages.json` mapping each [permitted ZIP filename](../easyembodied/workbench/packages.py) to its lowercase SHA-256. Only those entries are exposed. Each file must be a regular ZIP up to 96 MiB. The server verifies the hash again at download. This feature is off by default. Check upstream terms separately before redistributing data or model artifacts.

## Portability

After training all five students at three seeds, the arm models and the local gate, build an archive of your selected policies. It includes optional aggregate planner tables when present. A checksum inventory helps detect accidental changes. Only open archives from a trusted source. Extract into a clean directory. Set `run` to its `piano` and `root` to its `panda/v1` to use the same launcher. Model files, simulation assets and the software revision are separate dependencies. Re-training on different hardware can change the weights. The bundle also includes three optional PPO actors if present. Reuse them with `--ppo "$BUNDLE/piano-rl/actors"`. The bundle excludes the upstream VLA checkpoints.

```bash
python3 -B -S -m easyembodied.workbench.bundle --root "$base" "$base/reports/policies.zip"
python3 -B -S -m easyembodied.workbench.bundle "$base/reports/policies.zip"
```

[Regression tests](../easyembodied/tests/test_workbench.py) · [Routing tests](../easyembodied/tests/test_planning.py) · [Dataset safeguards](training.md) · [Legacy comparisons](results.md)
