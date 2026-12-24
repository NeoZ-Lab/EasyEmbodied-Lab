# EasyEmbodied Lab · Compare a policy with an alternative

**Author ZZH** · [简体中文](phase4.zh-CN.md) · [Home](../README.md) · [Architecture](../ARCHITECTURE.en.md)

The robot sent a press command on time. The key was still stuck. In the workbench you can stop at that frame and check what the policy asked for, what reached the motors and when the key finally moved.

## Start with the public charts

Extract the [project ZIP](https://github.com/NeoZ-Lab/EasyEmbodied-Lab/archive/refs/heads/main.zip) and open [`studies/index.html`](../studies/index.html). Its 38 tables cover 13 experiments, including the eight GPU studies below. Click any bar to use it as the reference. The chart computes differences from the displayed values and compares fractions as rates. You can also read the [numbers directly](../studies/summary.json).

1. Choose **SmolVLA · Camera and text**. Set **Front camera masked** as the reference. Compare **Wrist camera masked** for the first command and the first ten. How often did the gripper signal change sign? To find out whether the arm finished the task, open the separate SmolVLA control study.
2. In **Fast-RUA · Thresholds**, compare the fitted JEPA rule with the fitted mean for drift. Switch from **Immediate checks** to **Success**. Both methods succeeded 120/120 times. Which one took fewer measurements?
3. In **G1 · PPO**, compare the frozen GRU with the rule that uses contact and time. Then compare that rule with PPO. The PPO row pools three training seeds. Each seed ran the same 384 conditions.

If you prefer to serve these charts locally, use `python3 -B -S -m easyembodied.workbench --study studies/summary.json`. Add `--export result.html` to save a new copy instead. The charts work without a GPU, simulator or API key.

**What comes with the download?** The repository contains summary tables, code and instructions. No inference runs when you open the charts. To inspect a complete trial you need its local records. Trained policy bundles, individual evidence ZIPs, camera frames, full Studio assets and private API records stay on the machine that produced them. Check access and usage terms before preparing your own.

## What can I run with my setup?

With **Python alone**, edit [one decision rule](../examples/recheck.py) and run the command below. It scores your choices against recorded outcomes using the standard library.

If you have an **exported HTML report**, open it in a browser to review completed runs, including the sensor diagrams. The individual GPU lessons let you inspect recorded predictions without loading the models.

With **MuJoCo, the task assets and trained policies**, you can run two new simulations from the same start on CPU. After a run finishes, press Play or drag the timeline to review it.

```bash
python3 -B -S -m easyembodied lesson --methods base,mixed --policy examples/recheck.py
```

## Run the workbench

Set up [LeRobot on CPU](lerobot-libero.md) with Python 3.12. You can run either task on its own. Leave out the argument for the task you don’t need.

- For piano, install the [G1 assets](piano-setup.md). The [training guide](pianobc.md) sets `run` to a directory containing `compact/` and optionally `act/` and `dagger/`.
- For grasping, install the [Panda assets](../panda_lab/README.md). [Training the intervention model](intervention.md) gives you a `root` directory containing `fit/`.

A verified [local policy bundle](#portability) can supply those directories if you have one. Third-party weights and the task assets are separate downloads.

```bash
learn="$EMBODIED_DATA/lab-platform/lerobot-venv/bin/python"
export CUDA_VISIBLE_DEVICES="" OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
"$learn" -B -m easyembodied.workbench --piano "$run" --panda "$root/fit" --port 7877
```

Open `http://127.0.0.1:7877/#piano` for G1 or `http://127.0.0.1:7877/#panda` for Panda. For Chinese, insert `?lang=zh` before `#`. If you have the Studio meshes, you can switch to 3D. Otherwise the workbench draws a diagram from measured poses.

Running on a server? The service accepts only local connections. Run the following on your laptop, substituting your usual SSH address.

```bash
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:7877:127.0.0.1:7877 USER@SERVER
```

### Four experiments to try

**When did the note go wrong?** With seed 17, compare GRU with the policy that keeps retrying. The first commands differ at tick 38. The first difference in what the piano plays comes at tick 62. Both hit 15/16 targets. One extra late note accounts for the F1 scores of 0.9677 and 0.9375. Try jamming a different key or changing the training seed. With ACT, look for the steps where the controller takes a command from the queue. You can also hide sensor feedback on A.

**Can a fix make things worse?** Releasing early helps in `#piano/repeat`, but creates a duplicate onset in `#piano/other`. In `#panda/failure` the trained model fails where the original threshold succeeds. These examples illustrate individual decisions. See the tables for the full results.

**When did JEPA change the plan?** With the [AMMA files](amma.md), open `#panda/gate` or `#panda/planned`. On layout 6040 at 0.56 N, displacement alone suggests another measurement. The saved Qwen plan calls State-JEPA locally. Given both the displacement and prediction error, the second model chooses the old position. Both attempts succeed. Try the saved DeepSeek plan and the empirical table. Both make the same choice. Inspect the inputs or save the JSON. No API calls are made. The demo allows one query per comparison. The batch study allows one per four cases.

**Should the robot press again?** After the [PPO study](piano-rl.md), add `--ppo "$base/piano-rl/actors"`. Compare tick 67 of `#piano/dropped` with tick 65 of `#piano/blocked`. Look at the probability of canceling a retry, then find the first change in the command that reached the fingers. Keep PPO on A. On B, try GRU-17, the clock rule and the contact and clock rule. Changing the seed selects another PPO policy and keeps GRU-17 fixed.

## Read the experiments separately

The eight GPU studies below run without AMMA. Each guide lists its dependencies, commands, results and limits.

| Entry | What was run | Main result and scope |
|---|---|---|
| [G1 imitation](pianobc.md) | GRU, MLP, score-only GRU, LeRobot ACT and a DAgger round | 10,560 held-out episodes from 24 score families. Main F1 for expert, MLP, GRU, ACT and DAgger was 0.98925. One hand and five press requests. PD still drives the fingers. |
| [G1 PPO](piano-rl.md) | GPU training on 1,536 MuJoCo episodes. The actor gates retries from a frozen GRU. | 380/384 passes per seed vs 279 for GRU-17. Contact plus clock matched the learned actions in all 1,152 pairs. These families had already been inspected in the imitation study. |
| [Panda intervention](intervention.md) | Predict the value of checking again from paired outcomes | Joint model 216/216 at familiar forces and 189/192 at other forces. A calibrated threshold achieved 192/192 on the latter. Same workcell. |
| [Fast-RUA](rua-study.md) | Ask the same question with four sets of inputs and two option orders on 36 starts. | Follow Fast-RUA only if both votes agree without a tie. Otherwise keep the old position. Each condition succeeded 24/36 times even though the order changed many votes. |
| [Fast-RUA calibration](rua-calibration.md) | Fit on 36 cases, then test on 120 new starts. Inspect `#study/rua_cal`. | With surface drift, the fitted model needed 92 checks for 120 successes. A calibrated JEPA threshold needed 58. Other inputs collapsed to always checking. |
| [V-JEPA 2.1](jepa-study.md) | Frozen video representations plus a learned risk head | Four early frames led to 362/384 successes. Repeating one frame gave 327. A pixel baseline reached 374. |
| [V-JEPA forecast](jepa-forecast.md) | With the separate local lesson, try predicting the cup surface position 480 ms ahead in `#study/forecast`. | Across 320 held-out cases, mean error was 3.22 mm for four-frame features and 2.60 mm for pixels. The experiment ends before the grasp. |
| [SmolVLA](vla-study.md) | 36 LIBERO runs with 5, 10 or 25 commands per plan | 8/12 for each setting. Inspect Object and Goal for opposite effects. All fresh calls exceeded the 50 ms control period. |
| [SmolVLA inputs](vla-inputs.md) | 216 GPU predictions on 24 frames. Recompute a pair with [live CPU inference](vla-live.md). | Masking the wrist changed 89/240 gripper signs in the first ten commands. No predicted commands were executed in this test. CPU and GPU noise can differ. |
| [OpenPI](pi-study.md) | Two checkpoints on six starts with and without a temporary front-camera interruption | π0.5 10/12 and π0.5-JEPA 12/12. Two gains at the same reset index. Different checkpoints preclude attributing this to one component. |
| [AMMA](amma.md) | Adaptive scheduling, Fast-RUA deadlines and a separate Qwen/DeepSeek test | The primary selector spent 95/624 JEPA calls, with 623 successes, matching local control. No clear net gain. Both endpoint families missed all eight live deadlines. |

## Open just one study

If you have a local evidence ZIP, extract the whole archive and open `OPEN.html`. The link above the tables opens the interactive lesson. To check the numbers, unpack the matching source ZIP into the same fresh directory. Read `START.md` and inspect the code before running it. Check the upstream terms before sharing any observations or models.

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
