# EasyEmbodied Lab · Ask a local Fast-RUA model

**Author ZZH** · [简体中文](rua-local.zh-CN.md) · [Experiments](experiments.md) · [Model guide](../MODEL_GUIDE.en.md)

Why ask twice? The same two choices may get different answers if their order changes. This optional [worker](../easyembodied/rua_local.py) sends the original Panda wrist images and a short prompt to a local model. It asks once with **reuse** first and once with **inspect** first. It reports both votes and returns `fallback` on disagreement. The caller controls whether to trust a vote or let it expire. The worker cannot move the arm. No cloud API, trajectory outcomes, recorded ballots or simulator access are needed by the model process.

## Run a local comparison

First run `python -B -S -m unittest easyembodied.tests.test_rua_local` to check the wire format using only the standard library. The following optional experiment actually loads the model. It restarts the worker once to measure a different batching mode. Allow several minutes on a shared GPU.

Export `EMBODIED_DATA` to your external data root. Set `SIM_PY` to the Python executable from [Panda setup](../panda_lab/README.md). Set `RUA_PY` to a separate inference Python. We used Python 3.12, PyTorch 2.9.1+cu128, Transformers 5.5.4, Accelerate 1.14.0, Safetensors 0.8.0, NumPy 1.26.4 and Pillow 12.3.0. Use `RUA_MODEL` for a local directory containing a trusted [Fast-RUA checkpoint](https://huggingface.co/Haodong082399/Fast-RUA-4B-SFT/tree/80e4eac50d9a9a63e3c828af3ab6b6ec41c4d101), including `model.safetensors` and processor files. Keep weights outside Git. We measured SHA-256 `9df2b14eab3608b60ad6dbdf07471ec4c2b64304561edd988aeeeb713123aab2` for that weights file.

Set `RUA_GPU` to one CUDA UUID or index supporting BF16. The worker checks for 19 GiB of free memory and caps the PyTorch allocator at 16 GiB. CUDA context and driver memory are additional. The script builds 32 requests **before** any branch runs. Each of four previously used development starts includes normal and moving trays, two request times and two settings for JEPA. Only measurements available by the request frame enter the prompt.

```bash
: "${EMBODIED_DATA:?Set a data directory}"
: "${SIM_PY:?Set a Python executable for Panda}"
: "${RUA_PY:?Set a Python executable for Fast-RUA}"
: "${RUA_MODEL:?Set a local checkpoint directory}"
: "${RUA_GPU:?Choose one available CUDA device}"
export EMBODIED_DATA OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
work=$(mktemp -d "$EMBODIED_DATA/rua.XXXXXXXX")
echo "$work"
export HF_HOME="$work/hf" XDG_CACHE_HOME="$work/cache" TMPDIR="$work"
export CUDA_CACHE_PATH="$work/cuda" TRITON_CACHE_DIR="$work/triton"
CUDA_VISIBLE_DEVICES="" "$SIM_PY" -B - > "$work/requests.jsonl" <<'PY'
import json
from easyembodied.rua_local import request
from panda_lab.experiment import configure
from playground.observed import ObservedPanda
from playground.predict import attach
from playground.practice import cup_due

configure()
i = 0
for seed in (0, 1, 440, 447):
    for scene in ("normal", "shift"):
        w = attach(ObservedPanda(scene="home", seed=seed, mode="auto", challenge=scene))
        w.use_prediction = False
        for tick in (60, 72):
            while w.frame < tick:
                assert not w.terminal
                w.advance()
            assert len(w.raw_recent) >= 19 and cup_due(w) == (tick == 72)
            views = [w.first_view, w.optic]
            for peak in (max(list(w.raw_recent)[-19:]), None):
                i += 1
                obs = dict(robot="panda", ratio=peak, size=views[0]["size"],
                           estimated_mm=[1000 * float(x) for x in w.est],
                           wrist_age=[tick - v["capture_tick"] for v in views],
                           wrist_rgb332=[v["rgb"] for v in views])
                print(json.dumps(request(str(i), obs, lead_ticks=72-tick)))
PY
CUDA_VISIBLE_DEVICES="$RUA_GPU" "$RUA_PY" -Bu -m easyembodied.rua_local \
  --model "$RUA_MODEL" --warmup 2 < "$work/requests.jsonl" > "$work/serial.jsonl"
CUDA_VISIBLE_DEVICES="$RUA_GPU" "$RUA_PY" -Bu -m easyembodied.rua_local \
  --model "$RUA_MODEL" --warmup 2 --batch < "$work/requests.jsonl" > "$work/batch.jsonl"
```

## Inspect a vote

`request(id, obs, lead_ticks=0)` accepts the [Cup observation](../easyembodied/panda.py) or its dictionary representation. It sends two base64 RGB332 rasters of size 47 × 47, image ages measured from acquisition, and the earlier position estimate rounded to 0.1 mm. The optional JEPA scalar is the maximum raw error-to-threshold ratio over the last 19 available predictions. The [prompt](../playground/cup_infer.py) rounds it to three decimals. It can exceed six. A null ratio removes it. This experiment changes **what the model sees**. Removing the ratio in this script still runs the local predictor for the paired comparison.

The fixed prompt assumes the `protect_progress` plan. It makes no live Flash request. Positive `lead_ticks` changes the text to say the arm is approaching. At frame 60 for `shift-447` the images are 39 and 15 ticks old and the peak is 13.1545. At frame 72 they are 51 and 27 ticks old and the peak is 17.5225. Never send the later value in an early request.

The worker uses UTF-8 JSON Lines, one object per line, and exits when stdin closes. In a controller, keep the process alive and consume the `ready` line before submitting work. Handle `busy` or `unavailable` as startup failures. Separate stdout from stderr. Close stdin and wait for exit after the last reply. Bound the wait and terminate a stalled process if necessary.

- Use a unique printable ASCII `id` of 1–128 characters and the exact `evidence` fields produced by `request`. The ID is returned to the caller and stays outside the model input. Input lines may be at most 16 KiB including the newline. The worker rejects extra fields, malformed images, duplicate JSON keys, invalid numbers and invalid ages with `status=invalid`. A model failure emits `failed` and stops the worker.
- Accept only `ok` responses matching a still-pending request, the observation digest and the expected model hash. Reject replies from older episodes, obsolete branches or expired requests in the caller. A worker receiving multiple requests handles them in order. The caller owns admission control and deadlines.
- `runs` contains both ballots. Each `scores` pair is a softmax over the letter logits. `mass` is the combined probability assigned to the two letters among all tokens. Neither measures grasp success. An exact tie chooses the first listed letter in each order, matching the original rule. `tool` is the common vote or `fallback`. No fallback action is executed by the worker.
- `ms` covers prompt preparation through synchronized inference for the pair. A serial vote has its own `ms`. With `--batch` both votes share one forward pass and per-ballot `ms` is null. `load_ms` and `warmup_ms` are separate. `peak_mib` and `peak_reserved_mib` are the process lifetime peaks reported by PyTorch. Measure deadlines at the caller to include queueing, transport and dispatch.

Check both files from the same shell.

```bash
python3 -B -S - "$work" <<'PY'
from pathlib import Path
import json, sys, statistics
from easyembodied.rua_local import digest

def rows(name):
    p = Path(sys.argv[1]) / (name + ".jsonl")
    return [json.loads(line) for line in p.read_bytes().splitlines()]

inputs = rows("requests")
modes = []
for mode in ("serial", "batch"):
    ready, *answers = rows(mode)
    assert ready["status"] == "ready" and len(inputs) == len(answers) == 32
    for q, a in zip(inputs, answers):
        assert a["status"] == "ok" and a["id"] == q["id"]
        assert a["digest"] == digest(q["evidence"])
        assert a["model_sha256"] == ready["model_sha256"]
        assert a["tool"] == (a["normal"] if a["normal"] == a["reverse"] else "fallback")
    print(mode, ready["model_sha256"], statistics.median(a["ms"] for a in answers))
    modes.append(answers)
for a, b in zip(*modes):
    assert a["model_sha256"] == b["model_sha256"]
    assert [v["prompt_sha"] for v in a["runs"]] == [v["prompt_sha"] for v in b["runs"]]
print("Different decisions", sum(a["tool"] != b["tool"] for a, b in zip(*modes)))
PY
```

## What happened in our development check

We ran the script's 32 requests in each mode on one shared NVIDIA A800 80GB PCIe. The static branch and moving branch often share identical early wrist information. With the ratio hidden there were duplicate inputs, leaving **24 distinct inputs and four independent starts** per mode. We kept repeats for timing. We collected votes only. No grasp success rate can be inferred.

| Execution | Two-order median | Two-order p95 | Reuse | Rescan | Fallback |
|---|---:|---:|---:|---:|---:|
| Serial | 4795.18 ms | 5388.43 ms | 26 | 0 | 6 |
| Batched | 4885.83 ms | 5818.62 ms | 25 | 0 | 7 |

Each mode used two warmup requests with synthetic images. The worker timings above exclude startup and transport. The median single serial vote took 2397.26 ms. Peak allocation was 10488.75 MiB. Transformers reported an unavailable optimized linear-attention path and used PyTorch. It also warned about unavailable validation for axial rotary settings. Timings depend on the hardware, kernel selection and other workloads.

**Changing the batch can change the answer.** Despite identical prompt hashes, 3 of 64 ballot winners and 3 of 32 two-order results changed across modes. The largest absolute change in a conditional score was 0.03121. For example, request 7 (`shift-0`, frame 72) favored reuse in the reversed menu with a serial score of 0.53121. In the batch the same ballot tied at 0.5, so the first letter selected rescan. The two orders now disagreed. All three differences involved a tie. Record batching and numeric precision with the experiment. The default is serial.

The 12-tick lead at 25 Hz allows 480 ms. None of the early two-order requests finished within that time in either mode. Using those suggestions after the deadline would require a separate wait-enabled protocol. A previously recorded vote and a fresh GPU call have different costs.
