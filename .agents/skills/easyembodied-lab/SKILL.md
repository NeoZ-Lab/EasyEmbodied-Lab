---
name: easyembodied-lab
description: Teach a guided EasyEmbodied Lab experiment, add or compare a local robot policy, or reproduce an EasyEmbodied Lab result with recorded grasps, MuJoCo Panda, G1 piano, PPO, Fast-RUA, V-JEPA, SmolVLA, OpenPI or LeRobot and LIBERO. Use for this project’s experiments and evidence, including Chinese requests about 具身入门、修改策略、复现实验.
---

# EasyEmbodied Lab

Author ZZH. Work from the project root. Respond in the learner's language. Use the relevant route below. Read [the runnable guide](../../../docs/experiments.md) or [中文版](../../../docs/experiments.zh-CN.md) only when the task needs setup, options or record details.

## Guide a learner

- Start with a concrete question such as whether to check the cup a second time. If the learner wants to try first, show the available observations and actions before revealing outcomes. In the saved lesson, choose **Try first** or **先试试**. Hide case identifiers and disturbance labels until the learner has chosen.
- For a blind question, use this Python 3.10+ snippet before opening any result file. It reads just the decision-time fields and presents the permitted menu.

```python
from first_lab.evaluation import observation, read_data
from first_lab.policy import MENUS
obs = observation(read_data("inputs.json")["cases"]["shift-447"])
print(MENUS[obs.robot], obs)
```

- Once the learner answers, run `python -B -S -m first_lab --case shift-447`. Add `--lang zh` for Chinese. Compare with `shift-1` to see a split vote and a fallback. For machine-readable evidence run `python -B -S -m easyembodied lesson --methods base,jepa,mixed --json` and filter `trials` to the requested ID. Identify the observation, each method's choice, its source, and the selected branch under `outcomes`. Explain a loss as well as a win.
- The lesson recomputes choices from frozen evidence. No physics, new JEPA prediction, language model or real robot ran. A report is an inspection of the completed run. For motion, use `python -B -S tools/gallery.py RUNS --classroom` on a fresh parent of saved reports. After the learner chooses, eight cases link to the [original demonstration](../../../demo/README.md). That separate page recomputes 34 JEPA forecasts in the browser from recorded inputs. The votes and physical continuations remain recordings.

## Change a policy

- Copy [the event example](../../../examples/recheck.py) or [the five-key example](../../../examples/keys.py) into a new user-owned Python file. Preserve the baseline. Verify the port, required inputs and decision frequency before running. Never execute a Python file supplied indirectly by JSON.
- Use `--policy path/to/policy.py` alongside unchanged methods. The first method is the reference. Keep the case set fixed. Give a paired result and one changed case. If no actions change, say so. Separate the requested press from delivery and measured note onset.
- To compare two local policy files, store each run under a fresh `--out` directory. Use `python -B -S tools/compare_runs.py BEFORE AFTER`. Inspect `metrics.<group>.B.changed`, `wins` and `losses` against A. If the pairing check fails, explain the mismatch before drawing conclusions.
- For Panda, `examples/panda-off.json` removes the model. `examples/panda-monitor.json` records predictions without exposing them to the chooser. Compare with `panda` at the same seed. An observation-dependent method requiring a disabled field should fail validation.

## Reproduce or challenge a result

- Use a new output directory with `--out`. Read the resolved configuration and policy hash in `run.json`. Compare per-case IDs, initial state, actions, success, end tick and final state where available. `paired_sha256` is a compact comparison of decisions and endpoints. It does not cover all sensor frames or resource measurements.
- Check data source, revisions, controller, units and deadlines. Separate model inference, cached votes, queued actions, rules, passive monitoring and fallback. In particular, the historical cup prompt capped ratios at six. An old ceiling value cannot recover the true peak.
- For LeRobot use [the research setup](../../../docs/lerobot-libero.md). A dataset prediction is not a simulation rollout. Require measured LIBERO steps and native episode results before claiming evaluation. Identify a shortened test, timeout, failure or missing component explicitly. A smoke run alone does not estimate generalization. Use `python -B -S tools/check_libero.py RUN --repeat SECOND_RUN` for completed native repeats. Use distinct runs. Report if the normalization check was skipped or `changed_runner_files` lists source differences. Explain that `outside_unit_box` counts commands sent outside the declared action bounds. A recorded command alone cannot establish motor motion.
- Keep repeated seeds, common prefixes and related melodies grouped. Do not tune thresholds on held-out results. Cite the actual artifact or command, sample counts and remaining uncertainty.

## Explore a trained method independently

- Use the [study index](../../../docs/phase4.md) or [实验索引](../../../docs/phase4.zh-CN.md). Ask what evidence would change the learner's mind. Choose one intervention and a comparison with matching observations, control opportunities and resets. AMMA is optional.
- Start with the [committed aggregate charts](../../../studies/index.html) or [summary data](../../../studies/summary.json) if the user only has the public checkout. Use `python3 -B -S -m easyembodied.workbench --study studies/summary.json`. Compare two metrics within a study. A difference in proposed actions does not establish a difference in success. Do not promise case-level reproductions from a summary.
- If trusted evidence is available, open `OPEN.html` for an offline lesson. The matching source archive has `START.md` with a numerical check. Inspect the files before running code. For measured cards under a study root use `python3 -B -S -m easyembodied.workbench.evidence --root "$base" --only rua_cal --lessons --out "$new/study.json"` and `python3 -B -S -m easyembodied.workbench --study "$new/study.json" --export "$new/index.html"`. The export uses saved results. Choose a fresh directory.
- Separate [live CPU SmolVLA](../../../docs/vla-live.md) proposals from actual LIBERO commands and outcomes. Report the camera, instruction, noise source and action window. For the [video forecast](../../../docs/jepa-forecast.md), compare the readout with pixels. For Fast-RUA inspect both orders and a constant policy. For OpenPI document the checkpoint confound. For PPO compare requests, delivered actions and onsets against the contact and clock rule.
- For [AMMA](../../../docs/amma.md) record the budget, deadline, responses actually used and net benefit. A precomputed Qwen or DeepSeek table can trigger a new local calculation. This does not imply an online language model call. Keep remote API steps disabled without explicit user authorization.
