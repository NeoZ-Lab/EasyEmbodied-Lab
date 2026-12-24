# First Lab · When should the robot check again?

**Author ZZH** · [简体中文](README.zh-CN.md) · [Model guide](../docs/model-guide.md) · [EasyEmbodied Lab](../README.md)

The cup has moved. Should the robot reach for the old position or take another measurement? Change one line of Python and see which attempts turn out differently.

Run these commands from the project root with Python 3.10 or later. The exercise uses the standard library and the records in this checkout. You can run it offline on CPU without a simulator or an API key.

```bash
python -m first_lab
python -m first_lab --case shift-447
python -m first_lab --case g1-6
python -m first_lab --lang zh
```

## Change one decision

Find `mine` in the **Panda shifted** table. That’s your policy. It always chooses `reuse`, so the arm reaches for the last measured position. It succeeds **17/24** times.

Open [my_policy.py](my_policy.py). In `choose(obs)`, replace Panda’s `return "reuse"` with the line below. Leave the G1 rule alone for now.

```python
return "inspect" if obs.ratio > 1 else "reuse"
```

Run `python -m first_lab` again. The arm now checks the cup position when the prediction error exceeds the threshold. You should see **24/24** in the same row.

Next, try `return obs.with_jepa[0].choice`. That gives Fast-RUA’s first answer the final say. Which outcomes change?

Start with `shift-447`. JEPA flags a problem, yet Fast-RUA chooses `reuse` both times. Following that advice ends in failure at 5.48 s. Looking again lets the robot finish at 17.44 s.

In `shift-1`, reversing the options changes Fast-RUA’s answer. The controller uses the JEPA threshold to break the tie.

Now compare `g1-6` with `g1-3`. Fast-RUA consistently recommends waiting in both cases. Check how far the cup is off center to see why the controller accepts the advice only once.

## Read the evidence

The [evaluator](evaluation.py) reads [inputs.json](data/inputs.json) and passes your function a read-only observation, `obs`. It checks every policy’s choices before opening [outcomes.json](data/outcomes.json).

Your function runs with your local permissions. Only run code you trust, and keep the state of one trial from affecting later trials.

| Robot | Available actions |
|---|---|
| `panda` | `reuse` reaches for the last position. `inspect` measures the position again. |
| `g1` | `lift` raises the hand. `hold` waits another 0.72 s. `align` lines up a new grasp. |

`obs.ratio` tells you how large the prediction error is relative to a calibrated threshold. Panda takes the last 19 ratios, caps each at 6 and uses the largest. G1 averages the last four errors before dividing by its threshold. G1 also reports the jaw opening (`gap_mm`) and how far the cup is off center (`offset_mm`). The sign tells you the direction.

Compare `obs.with_jepa` with `obs.without_jepa` to see what changes when Fast-RUA can see the error ratio. In each set we asked twice, reversing the options on the second pass. Read `order` for the options, `scores` for the model’s preferences and `choice` for the selected action. When several actions tie for first, the earliest one in that list wins.

The exercise covers 108 decisions and 276 recorded outcomes. We saved the JEPA measurements and Fast-RUA scores in advance. G1 uses a fixed household plan from V4.1 Flash. Your run recalculates choices and statistics without calling any models.

## Interpret the rows

| [Rule](policy.py) | How it chooses |
|---|---|
| `mixed` | Panda follows Fast-RUA if both answers agree. Otherwise it uses the JEPA threshold. G1 lifts when the ratio is at most 1. Above 1, it considers both answers and checks the jaw opening and cup position. |
| `jepa` | Rescan or realign when the ratio exceeds 1. Otherwise reuse or lift. |
| `mask` | Fast-RUA can’t see the ratio. The controller still uses it to decide when to ask and what to do if the answers differ. |
| `no_jepa` | Neither Fast-RUA nor the controller sees the JEPA signal. Panda uses the old position if the answers differ. G1 still checks the geometry. |
| `geometry` | G1 only. Realign if the offset is missing, its magnitude exceeds 42 mm or the gap is under 55 mm. Otherwise wait if the gap exceeds 83 mm, and lift in all other cases. |

Use `mixed` as the reference. **Changed** counts cases where the row chose a different action. A **win** means this row succeeded where `mixed` failed. A **loss** means the opposite.

**Saved s** averages the time taken by `mixed` minus the time taken by this row, using only cases where both succeeded. A positive number means this row was faster. We count simulated time from reset to the end at 25 Hz and exclude inference time.

The two Panda conditions share 24 starts. G1 has 12 starts with five conditions each. Keep trials from the same start together when analyzing the results. On all 60 G1 trials, `mixed`, `no_jepa`, `mask` and `geometry` chose identical actions. These cases give us no evidence that consulting the model improves on geometry alone.

## Check the records

```bash
python -m first_lab --json
python -m first_lab --case g1-0 --json
python -m unittest discover -s first_lab/tests
```

The JSON includes case IDs, groups of related starts and a few more policies. `base` always picks the first option and `always` picks the last. With the ratio visible, `raw` follows the original order and `reverse` follows the reversed order. `blind` takes the first answer with the ratio hidden.

Maintainers with the separate recording archive can run `python -m first_lab.export ./recordings/models --check`. Point the command at the directory containing `index.json` and 108 `*.bin.gz` files. It verifies the recordings, forecasts, votes, decisions and paired summaries. Omit `--check` to rebuild the two bundled JSON files.
