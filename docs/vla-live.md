# Try SmolVLA on the local CPU

**Author ZZH** · [简体中文](vla-live.zh-CN.md) · [Recorded input study](vla-inputs.md) · [CPU worker](../easyembodied/vla_live/worker.py) · [Tests](../easyembodied/tests/test_vla_live.py)

Open `/live-vla.html?lang=en&frame=1` in your local workbench. Choose one of 24 saved observations. The first time you press Run the CPU loads SmolVLA. Each click makes two fresh predictions, even when you give both sides identical inputs.

## Try a controlled change

1. Choose Spatial start 4, tick 30. A gets both original images, the eight robot state values and the original instruction. B gets a black image in place of the wrist view. Click **Run A and B on CPU**. Follow the gripper curve as you move the slider from command 1 to command 10.
2. Select **Both views unchanged** and **Original**. With identical inputs and noise, the commands from A and B should match.
3. Try **Another task**, erase the text or type a short instruction. Changing the text restores the original images so you can see the effect of the words alone. Masking a camera afterward changes two things at once. The model reads your text directly, without translation. It can read up to 48 tokens, including the newline added by its processor.

Both sides use the same robot state and the same float32 Gaussian noise, drawn once on the CPU. The seed comes from the recorded frame. A CPU and a GPU can produce different samples from the same seed. When you repeat a CPU run, open **Trace this prediction** to check the noise digest and model revision.

Each prediction contains 50 commands with seven values apiece. The controller would normally keep the first 10. Compare command 1, command 10 alone, the first 10 together and the full 50. A change that stands out in one window can disappear in another.

MAE is the mean absolute difference between the commands after postprocessing and before clipping. Arm MAE leaves out the seventh value, which controls the gripper. A gripper flip means the value was positive on one side and zero or negative on the other. These commands never move the robot. To check contact or success, you need a simulation that executes them.

## One measured example

The local browser test used frame 1, CPU seed 4072 and two PyTorch threads. All five requests regenerated the same complete A block. The first took 29.85 seconds, including 24.58 seconds of setup. The other requests took 5.03–5.39 seconds each. Timings depend on load and hardware.

| Change in B | First 10 MAE | Gripper flips |
|---|---:|---:|
| Wrist camera masked, unchanged text | 0.4746 | 7/10 |
| Both views, “pick up the alphabet soup and place it in the basket” | 0.1671 | 3/10 |
| Original inputs | 0 | 0/10 |
| Empty instruction | 0.1324 | 2/10 |
| Both views, “把黑色碗放到盘子上。” | 0.1196 | 1/10 |

All rows use one frame. The last two change wording or language. Different commands tell us the input mattered. To test comprehension or task performance, we’d need more examples and actual outcomes.

## Local setup and command line

Use the existing CPU LeRobot environment and the [pinned snapshots](../easyembodied/libero_pins.json). The tested versions were LeRobot 0.7.1 and PyTorch 2.12.1+cpu. Set `EMBODIED_DATA` to the prepared data volume. The verified [input experiment](vla-inputs.md) must be under `lab-platform/phase4/vla-inputs/panel`. If using its standalone evidence archive, place the extracted `evidence/panel` directory there. Local model and processor snapshots are read from `lab-platform/cache/huggingface/hub`. The CPU worker writes its cache only under the sibling `phase4/vla-live` directory.

```bash
export EASYEMBODIED_VLA_PYTHON="$EMBODIED_DATA/lab-platform/lerobot-venv/bin/python"
python3 -B -S -m easyembodied.vla_live --frame 1 --mask wrist
python3 -B -S -m easyembodied.vla_live --frame 1 --instruction "put the bowl on the plate"
python3 -B -S -m unittest easyembodied.tests.test_vla_live -v
```

Each command line invocation closes its worker. The workbench keeps one serial worker so later predictions avoid reloading the model. It uses a CPU-only PyTorch build, two intra-op threads and one inter-op thread. The worker receives an isolated environment with GPU visibility disabled, local-only checkpoint paths and offline Hub settings. It rejects network connections. The browser uses only its local same-origin route.

## Server interface

Create one `easyembodied.vla_live.Session(root)` for the server. Set `root` to the prepared `vla-inputs` directory. A trusted interpreter may be set with `python=`, then `EASYEMBODIED_VLA_PYTHON` or the default `sys.executable`. Serve `session.page()` as UTF-8 HTML on GET `/live-vla.html`. Pass the parsed JSON body of POST `/api/vla` to `session.run(params)`. Return the resulting dictionary as JSON. Call `session.close()` at shutdown.

```json
{"frame":1,"mask":"wrist"}
```

Only an integer `frame` from 0 to 23, an optional `mask` from `none`, `front`, `wrist`, `both`, and an optional `instruction` are accepted. Omit the instruction to keep the original. An empty string clears it. Plain text is limited to 160 characters and normalized with NFKC. Paths, URLs, markup, control characters and unknown fields are rejected. Avoid sensitive text. Invalid input raises `ValueError`. A busy or unavailable worker raises `RuntimeError`. The response includes `a.actions`, `b.actions`, four metric windows, the noise digest, seed and timings in milliseconds.

The 24 camera pairs come from the eight baseline simulator prefixes in the recorded input study. The worker checks the frozen record and image digests and verifies the decoded RGB pixels. It reads only the observation, original prompt and seed for prediction. No saved action is supplied to the model.
