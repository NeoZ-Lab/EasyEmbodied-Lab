# EasyEmbodied Lab · Run a comparison

**Author ZZH** · [简体中文](experiments.zh-CN.md) · [Home](../README.md) · [Research environment](lerobot-libero.md) · [Data and training](training.md)

The gripper is about to descend. Should the arm trust the cup position it measured earlier? Try a rule on the recorded cases first. With Python 3.10 or later that’s enough to see which grasps you’d save. If you want to watch the physics change, run the same decision in MuJoCo. Neither route needs an API key.

The [workbench](phase4.md) also lets you compare trained policies and browse eight GPU studies. To change an instruction or hide a camera without moving the robot, try [SmolVLA on CPU](vla-live.md).

## 1. Start with the small offline lesson

Run this from the project root. The `-S` flag leaves installed packages out of the Python search path. The lesson reads local files and works offline without a GPU, model download or simulator.

```bash
python -B -S -m easyembodied lesson --methods base,jepa,mixed --policy examples/recheck.py
```

Add `--lang zh` for Chinese terminal output. To open a report in the browser, save each run in a new directory. If you don’t set `EMBODIED_DATA`, this example uses temporary storage. To keep your files, set the variable to a writable directory on your data drive.

```bash
export EMBODIED_DATA="${EMBODIED_DATA:-$(mktemp -d)}"
mkdir -p "$EMBODIED_DATA/reports"
runs=$(mktemp -d "$EMBODIED_DATA/reports/compare.XXXXXXXX")
python -B -S -m easyembodied lesson --policy examples/recheck.py --out "$runs/lesson"
```

Open the `index.html` path printed in your terminal. **Try first** hides the outcome until you choose an action. Switch to **Research** to compare policies, or append `#case=shift-447&a=jepa&b=mixed&view=research` to the file name to open a specific comparison. You can switch back to **Learn** or change languages at any point.

The page reads a finished run. It shows when a policy relied on a saved decision, made a new prediction during that run, or used an action left in the queue.

1. Compare the two votes with the error ratio. Both votes favor keeping the old measurement. The error threshold asks for another look.
2. Only then open the two outcomes. Reusing the observation misses in this case. The fresh measurement works.
3. Look for counterexamples on the other starts. The lesson has 108 decisions and 276 recorded outcomes. Panda shares 24 starts across two conditions. G1 has 12 starts with five related cases each. These are teaching examples.

As in [First Lab](../first_lab/README.md), the program asks for every choice before it opens the file of outcomes. The old Panda prompt rounded the error ratio and capped it at 6. If you see 6, the recording cannot tell you how much larger the original ratio was. The Fast-RUA scores describe which option the model preferred. They don’t tell you how often that action succeeds.

## 2. Add your own strategy

Copy the example, change a threshold in the copy, and give Python the new file path. Keep `mine` as a reference.

```bash
cp examples/recheck.py "$runs/try.py"
# Edit the comparison in try.py, then run both commands.
python -B -S -m easyembodied lesson --policy "$runs/try.py" --check
python -B -S -m easyembodied lesson --policy "$runs/try.py" --out "$runs/changed"
```

Add `--json` to print the full record. To check whether the settings work together, use `--check`. It validates the configuration without fetching files or running a model.

To save your own settings, copy a file from [examples](../examples) and pass its path instead of a preset name. The available JSON fields are `task`, `embodiment`, `methods`, `seed`, `device` and `parameters`. The command-line values of `--seed` and `--methods` take precedence. Separate method names with commas and put the reference first. The lesson always uses the same cases. Set `parameters.case` to inspect just one.

| Local policy | What is visible at the decision | Return value |
| --- | --- | --- |
| [recheck.py](../examples/recheck.py) on `grasp.choice` | Robot, recorded ratio, G1 visible geometry where available, forward and reversed ballots with and without a score | Panda `reuse` or `inspect`. G1 `lift`, `hold` or `align` |
| The same file on `cup.check` | 19 causal samples, the latest wrist estimate, two earlier wrist images, their distinct ages and the visible depth displacement. Raw ratio and old peak only in control mode | `reuse` or `inspect` once. Existing motion and grasp controllers finish the episode |
| [keys.py](../examples/keys.py) on `key.intent5` | Upcoming score phase, current and next key, completed tick, measured hinge angles and velocities, finger positions, previous request | Five binary presses ordered C5 through G5 at 25 Hz. G1 balance, fingers, contact and scoring stay in Studio |
| [balance.py](../examples/balance.py) on `cart.push` | Native cart position, velocity, pole angle and angular velocity | 0 or 1 at 50 Hz |

In your Python file, use `PORTS` to say what the policy controls, `REQUIRES` to list the observations it needs and `HZ` to set how often it acts. Use `None` if it acts only when an event occurs. A rule without memory needs just `choose(obs)`. If it remembers earlier steps, add `reset()` with no arguments to clear that memory before each trial.

The policy may use only the observations available at the decision. Keep outcome labels and private simulator fields out of it. Both `--policy` and `--adapter` execute Python with your local permissions, without a sandbox. Only run files you trust. JSON cannot choose executable files.

### Compare two versions of the same policy

In the project root, make a copy of [recheck.py](../examples/recheck.py) named `my_rule.py`. Change just `ratio > 1.0` to `ratio > 6.0`. Remember the cap in the old recordings. Can any of those ratios now trigger a check?

Keep the report from step 1. The [comparison tool](../tools/compare_runs.py) reads both reports without executing either policy. It checks that the seed, case order, starting observations and possible actions match. A missing case stops the comparison. For native LIBERO runs, use the [trace audit](lerobot-libero.md).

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

**Panda.** At frame 72 every policy can use the old position or take another measurement. MuJoCo restores the same state before trying each action. The original exercise also offers a shortcut to the threshold rule.

- With JEPA off, the runner skips both prediction and any vote lookup that needs it.
- In monitor mode, the runner logs the prediction and hides it from the policy.
- In control mode, the policy can read the full ratio and the earlier capped feature. The runner rejects a policy that needs a missing field before the trial begins.

The `visual` rule tracks the center of the visible cup surface using a depth camera and a simulation mask. It has an extra sensor compared with a wrist-camera-only policy. Both still have the same two actions.

**Force sweep.** Open `forces/index.html#view=research&case=pulse-901-0.25&a=visual&b=raw_peak&cost=10`. Find the reason for the disagreement, then move the cost slider. It rescales the saved results for A and B across all conditions using `(100 × successes − penalty × rescans) / cases`. Actions, elapsed time and success rates stay fixed. To change the experiment, copy [the configuration](../examples/panda-forces.json) and keep `scene="both"`. `panel.starts` counts consecutive starts from `seed` through at most 99999. Supply two to nine distinct forces in `panel.forces` between 0 and 1.5 N, including a zero baseline. Rerun into a new directory.

**Piano.** The policy sees the state at `t` and requests a press. The controller processes it at `t+1`. If the actuator jams, the key may stay up. We count a note only when the key moves past its threshold.

Compare `auto` and `retry` on `delay6-8-0`. Both can pass with F1 ≥ 0.90 and a stable stance. Check for an extra strike even when both pass. The clean 16-note phrase tests the instrument and the interface. This example uses a hand-written rule. See [imitation learning](pianobc.md) to train a policy.

## 4. Load a different simulator

Install `gymnasium==1.4.0` in a separate environment or use the [research environment](lerobot-libero.md). The [CartPole adapter](../examples/cartpole.py) exports a `TASK` using [the binding type](../easyembodied/config.py) and calls native Gymnasium `reset` and `step`. It requires no edits to the built-in list. An adapter supplies a validated options object, native loop, and a row of observations, decisions and measured outcomes per reset. Call `cfg.begin_episode()` at each new start for a local policy. For LeRobot use [its policy extension mechanism](https://huggingface.co/docs/lerobot/en/bring_your_own_policies) and native processors.

```bash
python -B -m easyembodied examples/cartpole.json --adapter examples/cartpole.py --policy examples/balance.py --out "$runs/cart"
```

The cart succeeds only when it survives 500 controls and the environment truncates on time without physical termination. Inspect `terminated` and `truncated` separately. For the first native VLA experiment, move to [LeRobot and LIBERO](lerobot-libero.md).

## 5. Read and repeat a result

Each run saves three files. Open `index.html` to review it, `run.json` to check individual decisions, or `config.json` to see the exact settings. To repeat a run, use the same configuration and trusted code with a new `--out` directory. The report identifies modules by SHA-256. The saved configuration leaves out local paths, so pass `--adapter` and `--policy` again if you used them.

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
