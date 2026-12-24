# EasyEmbodied Lab · Run a comparison

**Author ZZH** · [简体中文](experiments.zh-CN.md) · [Home](../README.md) · [Research environment](lerobot-libero.md) · [Data and training](training.md)

A useful first question is whether a robot should look again before lowering its gripper. You can answer it three ways. Choose on a recorded observation, replay a fresh physical fork, or add a decision rule and find the cases it changes. Each route works without an API key. The first needs only Python 3.10 or later.

For the next step, open the [policy workbench](phase4.md). It compares new MuJoCo pairs, links to the eight independent GPU studies and offers a separate [SmolVLA CPU input experiment](vla-live.md).

## 1. Start with the small offline lesson

From the repository root, run the comparison below. `-S` disables installed site packages. The command needs no internet, GPU, model download, package manager or simulator.

```bash
python -B -S -m easyembodied lesson --methods base,jepa,mixed --policy examples/recheck.py
```

Add `--lang zh` for Chinese console text. To inspect the evidence in a browser, use a new directory for each run. The commands below use a temporary directory if you have not set `EMBODIED_DATA`. For persistent work set it to a writable directory on your data volume first.

```bash
export EMBODIED_DATA="${EMBODIED_DATA:-$(mktemp -d)}"
mkdir -p "$EMBODIED_DATA/reports"
runs=$(mktemp -d "$EMBODIED_DATA/reports/compare.XXXXXXXX")
python -B -S -m easyembodied lesson --policy examples/recheck.py --out "$runs/lesson"
```

Open the printed `index.html`. Open **Try first** to see only the observations and available choices. Choose a skill to reveal the measured result. Switch between English and Chinese, **Learn** and **Research** to compare methods. Try `#case=shift-447&a=jepa&b=mixed&view=research` after the file name. The report reads the completed run locally. It can show a recorded decision, a live model call made during the run, or an action taken from a model's queue.

1. Compare the two votes with the error ratio. Both votes favor keeping the old measurement. The error threshold asks for another look.
2. Only then open the two outcomes. Reusing the observation misses in this case. The fresh measurement works.
3. Look for counterexamples on the other starts. The lesson has 108 decisions and 276 recorded outcomes. Panda shares 24 starts across two conditions. G1 has 12 starts with five related cases each. These are teaching examples.

The lesson uses the original [First Lab](../first_lab/README.md) planner. It computes choices first, then opens the outcome file. Its Panda ratio is the rounded prompt feature capped at six. The exact peak above this limit cannot be reconstructed from that recording. A recorded Fast-RUA ballot is a preference between choices, not a calibrated success probability.

## 2. Add your own strategy

Copy an example into a new file, change its rule, and pass the path explicitly. For example, compare a different threshold while leaving the original `mine` policy untouched.

```bash
cp examples/recheck.py "$runs/try.py"
# Edit the comparison in try.py, then run both commands.
python -B -S -m easyembodied lesson --policy "$runs/try.py" --check
python -B -S -m easyembodied lesson --policy "$runs/try.py" --out "$runs/changed"
```

Use `--json` for the full record on stdout. `--check` only validates the binding. It does not fetch assets or run inference. JSON accepts `task`, `embodiment`, `methods`, `seed`, `device` and `parameters`. Copy a file from [examples](../examples) and pass its path in place of the preset name. `--seed` and the comma-separated `--methods` override the configuration. The first selected method is the paired reference. The fixed lesson has no random sampling. Select a single recorded ID through `parameters.case`.

| Local policy | What is visible at the decision | Return value |
| --- | --- | --- |
| [recheck.py](../examples/recheck.py) on `grasp.choice` | Robot, recorded ratio, G1 visible geometry where available, forward and reversed ballots with and without a score | Panda `reuse` or `inspect`. G1 `lift`, `hold` or `align` |
| The same file on `cup.check` | 19 causal samples, the latest wrist estimate, two earlier wrist images, their distinct ages and the visible depth displacement. Raw ratio and old peak only in control mode | `reuse` or `inspect` once. Existing motion and grasp controllers finish the episode |
| [keys.py](../examples/keys.py) on `key.intent5` | Upcoming score phase, current and next key, completed tick, measured hinge angles and velocities, finger positions, previous request | Five binary presses ordered C5 through G5 at 25 Hz. G1 balance, fingers, contact and scoring stay in Studio |
| [balance.py](../examples/balance.py) on `cart.push` | Native cart position, velocity, pole angle and angular velocity | 0 or 1 at 50 Hz |

Declare `PORTS`, `REQUIRES` and `HZ` in the file. Use `None` for an event. Implement `choose(obs)` as a stateless function or supply a no-argument `reset()` to clear memory before each trial. Never access outcomes or private simulator fields. Explicit `--policy` and `--adapter` arguments execute local Python and require trusted code. A Python module is not an isolation boundary. JSON cannot select a file to execute.

### Compare two versions of the same policy

Copy [recheck.py](../examples/recheck.py) to a new local `my_rule.py` in the checkout. Change only `ratio > 1.0` to `ratio > 6.0`. Use the first lesson report from step 1. All paths below are local. The [comparison tool](../tools/compare_runs.py) reads both records without executing the policy files. It checks the seed, trial order, initial observations and available branches. It rejects missing cases. Compare native LIBERO repeats separately with [the trace audit](lerobot-libero.md).

```bash
python -B -S -m easyembodied lesson --policy my_rule.py --out "$runs/edited"
python -B -S tools/compare_runs.py "$runs/lesson" "$runs/edited" | python -m json.tool
```

`metrics.shift.B` reports the edited method relative to the original. Expect 24 changed actions, no rescues and seven losses. Trace `shift-447` first. To choose named methods, supply `--a` and `--b`. The default is `custom` on both sides.

## 3. Run new MuJoCo experiments

[Install the Panda assets](../panda_lab/README.md) or [install the G1 piano](piano-setup.md). Both use the same [two-package requirements](../panda_lab/requirements.txt). Use the simulator Python in the same shell as above. Neither example needs the full Studio archive. Keep the two robots' assets in the same data directory if you want to run both.

```bash
python -B -m easyembodied panda --policy examples/recheck.py --out "$runs/cup"
python -B -m easyembodied examples/panda-off.json --out "$runs/off"
python -B -m easyembodied examples/panda-monitor.json --out "$runs/monitor"
python -B -S tools/compare_runs.py "$runs/off" "$runs/monitor" --a visual --b visual
python -B -m easyembodied examples/panda-panel.json --out "$runs/paired"
python -B -m easyembodied examples/panda-forces.json --out "$runs/forces"
python -B -m easyembodied piano --policy examples/keys.py --out "$runs/keys"
python -B tools/check_parity.py --require-all --json > "$runs/parity.json"
```

**Panda.** The task clock offers two physical options at frame 72. The legacy practice screen can also offer a shortcut to the threshold rule. Turning the model off removes its inference and any dependent ballot lookup. Monitoring logs its predictions but hides them from the decision. Control mode makes both the uncensored and legacy features available. A policy that requires missing information fails preflight. Both continuations execute from the same restored state. `visual` uses the change in a visible surface centroid on the calibrated simulator depth and segmentation camera. It has access to an extra sensor compared with a wrist-only policy. All methods share the same available physical alternatives.

**Force sweep.** Open `forces/index.html#view=research&case=pulse-901-0.25&a=visual&b=raw_peak&cost=10`. Find the reason for the disagreement, then move the cost slider. It rescales the saved results for A and B across all conditions using `(100 × successes − penalty × rescans) / cases`. Actions, elapsed time and success rates stay fixed. To change the experiment, copy [the configuration](../examples/panda-forces.json) and keep `scene="both"`. `panel.starts` counts consecutive starts from `seed` through at most 99999. Supply two to nine distinct forces in `panel.forces` between 0 and 1.5 N, including a zero baseline. Rerun into a new directory.

**Piano.** The request at observation `t` is processed at `t+1`. The actuator can block the request, and a note sounds only when the key crosses a measured threshold. Try comparing `auto` and `retry` on `delay6-8-0`. Check false positives and note F1 even if both episodes pass. Passing requires F1 ≥ 0.90 and a stable stance. A clean 16-note phrase is an instrument and interface check. The new strategy is a user rule, not a trained imitation policy.

## 4. Load a different simulator

Install `gymnasium==1.4.0` in a separate environment or use the [research environment](lerobot-libero.md). The [CartPole adapter](../examples/cartpole.py) exports a `TASK` using [the binding type](../easyembodied/config.py) and calls native Gymnasium `reset` and `step`. It requires no edits to the built-in list. An adapter supplies a validated options object, native loop, and a row of observations, decisions and measured outcomes per reset. Call `cfg.begin_episode()` at each new start for a local policy. For LeRobot use [its policy extension mechanism](https://huggingface.co/docs/lerobot/en/bring_your_own_policies) and native processors.

```bash
python -B -m easyembodied examples/cartpole.json --adapter examples/cartpole.py --policy examples/balance.py --out "$runs/cart"
```

The cart succeeds only when it survives 500 controls and the environment truncates on time without physical termination. Inspect `terminated` and `truncated` separately. For the first native VLA experiment, move to [LeRobot and LIBERO](lerobot-libero.md).

## 5. Read and repeat a result

Each output has a resolved `config.json`, an evidence record `run.json` and a standalone `index.html`. Reuse the configuration with the same trusted files and a different `--out` path. Local module contents are identified by SHA-256. File paths are deliberately absent from the saved config. Re-supply `--adapter` and `--policy` when applicable.

- `trials` contains the observed inputs, committed actions, sources, outcomes and any per-step stream. The initial identifier refers to the MuJoCo integration state for physical forks and to an observation fingerprint for LIBERO. A matching observation alone cannot establish that every hidden simulator variable is equal.
- `metrics` counts wins and losses against the first method within each group. A win means only the alternative succeeded. Saved seconds are averaged only over joint successes. A dash means the quantity is unavailable. A different name counts as a change only if the selected action or delivered command sequence changed.
- `manifest.paired_sha256` compares actions and endpoints, excluding wall time. For stronger checks use [physical parity](../tools/check_parity.py) or the [LIBERO trace audit](../tools/check_libero.py). Keep unsuccessful results. The reports support inspection and are not training datasets.

To open all completed reports in one place, run `python -B -S tools/gallery.py "$runs"` after generating them. It creates a bilingual `index.html` and refuses to replace an existing file. Select an exercise or jump to a successful or failed rollout when both are available. The gallery reads completed local runs, including previews. Keep it private alongside the reports.

To include the original interactive lessons, build the index once with `python -B -S tools/gallery.py "$runs" --classroom` in place of the preceding command. This also copies three standalone pages into a new `classroom/` directory. On eight illustrated cases, choose an action first and then follow **See this case in motion**. Use J and F to toggle JEPA and Fast-RUA on side A. Your browser recomputes 34 forecasts per case from recorded inputs. Votes and physical motion are recordings. [Tray forces](../panda_lab/example.html) and [the LIBERO monitor](../vla_lab/monitor.html) are earlier, separate studies. They do not extend the new evaluation sample.

**On a remote machine** serve only your chosen output folder. The built-in server needs no additional framework.

```bash
python -m http.server 8765 --bind 127.0.0.1 --directory "$runs"
```

On your computer run `ssh -N -L 8765:127.0.0.1:8765 user@server`, then open `http://127.0.0.1:8765/` for the gallery or `http://127.0.0.1:8765/lesson/` for one report. The reports show completed experiments. [Studio](studio.md) remains the entry for live interactive control when its separate assets are available.
