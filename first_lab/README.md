# First Lab · When should the robot check again?

**Author ZZH** · [简体中文](README.zh-CN.md) · [Model guide](../MODEL_GUIDE.en.md) · [EasyEmbodied Lab](../README.md)

Run these commands from the repository root with Python 3.10 or later. Use the standard library on a CPU. No downloads, keys or simulator are needed.

```bash
python -m first_lab
python -m first_lab --case shift-447
python -m first_lab --case g1-6
python -m first_lab --lang zh
```

## Change one decision

Read the `mine` row for Panda shifted. Reusing the old cup location succeeds **17/24** times. Open [my_policy.py](my_policy.py). Replace the Panda return line in `choose(obs)` with this line.

```python
return "inspect" if obs.ratio > 1 else "reuse"
```

Run `python -m first_lab` again. Expect **24/24** on shifted cups. Keep the G1 return line unchanged to isolate the edit. Then try returning `obs.with_jepa[0].choice` and check what the first Fast-RUA vote would do.

Inspect `shift-447`. Both vote orders choose `reuse` despite an alert. The combined policy fails at 5.48 s. A fresh scan succeeds at 17.44 s. Compare `shift-1`, where the two votes disagree and the threshold takes over. On G1, compare `g1-6` with `g1-3`. Both votes say to wait in both cases. The cup offset changes which action the local controller allows.

## Read the evidence

Use [inputs.json](data/inputs.json) to inspect the measurements. The [evaluator](evaluation.py) passes only a frozen observation to your function. It validates all selected actions before opening [outcomes.json](data/outcomes.json). Write trusted, stateless Python. The function runs locally with your permissions.

- Choose `reuse` or `inspect` on `panda`. Choose `lift`, `hold` for 0.72 s, or `align` for a new grasp on `g1`.
- Read `obs.ratio` as JEPA prediction error relative to a calibrated threshold. Panda caps each of the last 19 ratios at 6 and takes the maximum. G1 divides the mean of the last four errors by its threshold. G1 also supplies `gap_mm` and signed `offset_mm`.
- Compare `obs.with_jepa` and `obs.without_jepa`. Each holds forward and reversed menu votes. Inspect each vote's `order`, `scores` and `choice`. Scores measure menu preference. Exact ties favor the first tied entry.

Reuse the recorded JEPA measurements, Fast-RUA scores and simulated outcomes for 108 decisions and 276 branches. Recompute only the choices and statistics. The G1 household plan from V4.1 Flash stays fixed. This exercise makes no model calls.

## Interpret the rows

| [Rule](policy.py) | How it chooses |
|---|---|
| `mixed` | Panda accepts agreement and uses the JEPA threshold on disagreement. G1 lifts at or below 1. Above 1 it checks both votes against geometry. |
| `jepa` | Rescan or realign when the ratio exceeds 1. Otherwise reuse or lift. |
| `mask` | Hide the ratio from Fast-RUA. Keep the JEPA trigger and fallback. |
| `no_jepa` | Also disable the trigger and fallback. Reuse on Panda disagreement. Keep the G1 geometry checks. |
| `geometry` | On G1, realign for missing offset, absolute offset over 42 mm or gap below 55 mm. Otherwise hold for a gap over 83 mm and lift for smaller gaps. |

Compare each row against `mixed` on matching decisions. Count different actions, wins and losses for that row. Average **mixed time minus row time** only when both succeed. Positive means faster. Time runs from reset to episode end at 25 Hz and excludes inference latency.

Keep related starts together. Panda tests the same 24 starts twice. G1 tests five conditions on each of 12 starts. The 60 G1 decisions give identical actions for `mixed`, `no_jepa`, `mask` and `geometry`. They establish no gain over geometry alone. Treat changes here as exploratory.

## Check the records

```bash
python -m first_lab --json
python -m first_lab --case g1-0 --json
python -m unittest discover -s first_lab/tests
```

Read the JSON for case IDs, start groups and extra controls. Compare `base` and `always` for constant choices. Use `raw` and `reverse` for each order with the ratio, or `blind` for the forward order without it.

Maintainers with the separate recording archive can run `python -m first_lab.export ./recordings/models --check`. Point the command at the directory containing `index.json` and 108 `*.bin.gz` files. It verifies the recordings, forecasts, votes, decisions and paired summaries. Omit `--check` to rebuild the two bundled JSON files.
