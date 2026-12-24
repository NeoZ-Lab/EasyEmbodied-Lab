# Predicting cup displacement 480 ms ahead

Author ZZH · [简体中文](jepa-forecast.zh-CN.md)

Pause at frame 60. By frame 72, how many millimeters will the visible center of the cup surface have moved?

In the [risk study](jepa-study.md), we asked whether the old cup position would lead to a failed task. Here we keep V-JEPA 2.1 frozen and fit a model that predicts two numbers, the horizontal and vertical displacement in the measurement plane. We stop before the arm chooses whether to measure again. These results tell us how close the prediction was, without testing the grasp.

## What happened

On 320 new cases, the four-frame model missed the measured position by **3.22 mm** on average. A simpler method, ridge regression on low-resolution RGB pixels, missed by **2.60 mm**. V-JEPA was closer in 119 cases and farther away in 201.

Subtracting the pixel baseline’s error from V-JEPA’s gave a mean paired difference of **+0.616 mm**. Resampling layouts gave a 95% interval of **[+0.454, +0.785] mm**. For the 240 cases with pushes absent from training, the difference was +0.741 mm [+0.544, +0.948].

| Input and method | Mean error (mm) | Median (mm) | p95 (mm) |
| --- | ---: | ---: | ---: |
| Four RGB frames, V-JEPA | 3.22 | 3.12 | 6.34 |
| Same frames, 18 × 18 RGB pixels | 2.60 | 2.52 | 4.99 |
| Last frame repeated, refitted V-JEPA head | 3.10 | 2.89 | 6.49 |
| Reversed frames, original four-frame head | 8.09 | 7.39 | 17.85 |
| RGB colour tracker, fitted head | 3.19 | 3.09 | 6.78 |
| RGB colour tracker, constant velocity | 6.91 | 6.72 | 16.68 |
| Zero displacement | 5.97 | 4.43 | 14.19 |
| Mean training displacement | 6.19 | 5.40 | 14.63 |
| Additional segmented depth, fitted head | 3.74 | 3.06 | 9.72 |
| Additional segmented depth, constant velocity | 8.34 | 7.67 | 18.34 |

Reversal increased error, but a model using only tick 60 remained competitive. Four frames minus one repeated frame gave +0.120 mm [−0.019, +0.254]. Temporal sensitivity alone does not establish an advantage from observing motion. A hard case was layout 7522 at 0.58 N. V-JEPA predicted (+0.2, +1.4) mm and the measured change was (−2.4, +11.0) mm. The endpoint error was 9.91 mm. At layout 7500 and 0.69 N, the measured change was nearly zero and the error was 7.52 mm.

## How to read the numbers

- A fixed 144 × 144 synthetic RGB camera observes the tray and cup at ticks 51, 54, 57 and 60. All images precede the target by at least 12 ticks at 25 Hz. The two-output head predicts Δx and Δy directly. It never needs the current depth centroid at inference.
- To score the forecast, a separate calibrated [segmented depth camera](../playground/features.py) averages the visible 3D hits on the synthetic mug surface. The target is its XY reading at 72 minus that at 60, multiplied by 1,000. Endpoint error is the Euclidean length of the difference between predicted and measured vectors. Sampling and visibility affect this reading. It is only a proxy for cup translation.
- [Five ridge heads](../easyembodied/jepa_forecast/model.py) fit 560 training examples on 80 layouts. Each selects among seven penalties on 168 validation examples from another 24 layouts. The RGB models use the sealed development arrays from the earlier study. Only early and repeated-last encoder features enter fitting. The old risk scores, action labels, force and seed never enter the heads. The older test index is used only for overlap checks.
- The comparison uses 40 new reset seeds 7500–7539, each with eight tray-force magnitudes from 0 to 1.06 N. Only 0 and 1.06 N were also in training. All methods share cases. For each of 4,000 paired bootstrap draws the unit is the entire layout, preserving all eight forces. Intervals describe variability across these layouts under a fixed model, scene, camera and force grid.
- The RGB tracker uses the known cup liner colour (109, 201, 180). It projects the colour centroid with a nominal plane at 40 mm above the origin, about 1.82 mm per pixel. Its constant-velocity forecast multiplies the tick 51–60 displacement by 12/9. Its learned version uses three XY offsets from tick 51 and their componentwise squares. The two depth controls substitute the four early segmented depth readings. Only these controls receive depth at prediction time.
- The V-JEPA input is a 2,816-value vector from two spatially pooled temporal bins. A single A800 encoded 960 new clips including the two controls. PyTorch peaked at 2,424 MiB allocated and 2,830 MiB reserved. The encoder stays frozen. This measures a supervised readout of its representation in one simplified scene.

## Verify recorded data

Unpack source and evidence archives separately. In the source root run the following with Python 3.10+ and NumPy. The records folder contains both `reference/` and `forecast/`.

```bash
records=/absolute/path/to/records
JEPA_SIM_PYTHON=python3 bash tools/jepa_forecast.sh verify "$records/reference" "$records/forecast"
python3 -B -m unittest easyembodied.tests.test_jepa_forecast
```

Verification checks the observation hashes and layout separation, refits 35 validation candidates, recomputes all forecasts from the saved embeddings, checks the later measurement receipt and rebuilds the report. It uses stored GPU outputs and simulation readings. The [numerical archive](../easyembodied/jepa_forecast/bundle.py) contains only JSON and NumPy arrays. `predictions.npz` stores one XY vector per method and row in `test.json`. `future.npz` contains the separately measured tick-72 surface. `summary.json` includes every force group, intervals, hard cases and evidence hashes.

## Run new measurements

Use the [local Panda and V-JEPA installation](jepa-study.md) and an existing study directory or the unpacked `reference/` folder. Provide a new output directory outside the checkout, one physical GPU UUID and a GPU with at least 8 GiB free. All assets must already be installed. The [launcher](../tools/jepa_forecast.sh) defaults to four CPU workers and uses a 7 GiB PyTorch allocator cap.

```bash
export EMBODIED_DATA=/absolute/path/to/installed/data
ref=/absolute/path/to/reference
out=/absolute/path/to/new-forecast
CUDA_VISIBLE_DEVICES=GPU-xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx tools/jepa_forecast.sh run "$ref" "$out"
python3 -B -m easyembodied.jepa_forecast.bundle /absolute/path/to/jepa-forecast-source.zip
python3 -B -m easyembodied.jepa_forecast.bundle /absolute/path/to/jepa-forecast-evidence.zip --evidence "$ref" "$out"
```

The [capture process](../easyembodied/jepa_forecast/sensors.py) stops at tick 60. After all predictions are written, a separate process recomputes them on the CPU, logs the prediction hash and replays each simulation to tick 72. It requires identical early RGB, depth and reset fingerprints before accepting a future target. No model downloads or remote calls are used.
