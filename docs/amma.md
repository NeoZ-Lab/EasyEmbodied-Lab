# EasyEmbodied Lab · When should a robot ask another model?

**Author ZZH** · [简体中文](amma.zh-CN.md) · [Workbench](phase4.md) · [Panda value models](intervention.md)

The arm has to decide whether to measure the cup position again. A small local model can already make that call. If a second model rarely changes the decision, how much time should we spend asking it?

We call this experiment **Adaptive Multi-Model Agent (AMMA)**. In the main test the local policy and AMMA both succeeded 623 times in 624 trials. Asking for extra predictions saved a few measurements, but we couldn’t establish a net gain after accounting for their cost.

AMMA is optional. The [video experiment](jepa-study.md), [Fast-RUA input tests](rua-study.md) and [SmolVLA control study](vla-study.md) all run on their own.

## Reproduce a local routing study

Complete the [Panda comparison](intervention.md) first, including training and testing. Keep `sim` and `root` in that shell and use the `fit` directory from the same run. Choose a fresh output directory each time. This part runs on CPU and needs no API key.

```bash
export CUDA_VISIBLE_DEVICES="" OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
fit="$root/fit"
out=$(mktemp -d "$EMBODIED_DATA/amma.XXXXXXXX")
"$sim" -B -m easyembodied.amma cpu --fit "$fit" --out "$out/cpu" --workers 4
"$sim" -B -S -m easyembodied.amma verify --fit "$fit" --out "$out/cpu"
"$sim" -B -S -m easyembodied.amma.matched --study "$out/cpu" --out "$out/matched"
```

[Configuration](../examples/amma.json) · [Fork](../easyembodied/amma/opportunity.py) · [Gate](../easyembodied/amma/routing.py) · [Verifier](../easyembodied/amma/verify.py)

At tick 72 every policy sees the same observations and gets the same choice. The first network estimates how much better the arm would score if it checked again instead of reaching for the old position. We call that difference ΔU.

The scheduler then decides whether to call State-JEPA. If it does, the CPU uses only the history available at that point. It compares predictions made three steps earlier with the observations that have since arrived. A second network gets the largest of the last 19 errors, without clipping. If the scheduler skips the call, the predictor never runs.

All methods use the same saved high-level plan and controller. This comparison uses no VLA, remote language model or RL policy. We test the [video encoder](jepa-study.md) separately.

We record the choice before running either action to completion. Then we run both from the same state. Success earns 1 point and failure earns 0. To calculate utility U, subtract 0.004 per simulated second, counting a failure as 64 seconds. The initial rescan costs 0.025, each realignment costs 0.005 and each violation costs 0.04.

Calling State-JEPA costs another 0.001 plus 0.004 times the median extra seconds measured during calibration, or 0.00100382742 in this run. These charges are scoring assumptions. The workbench shows the score for one trial before model costs. The tables below include them.

- **Calibration.** We tried nine pushes on each of 72 layouts (5000–5071). We grouped trials by how far the cup moved, in 2 mm intervals. Within each group we calculated the mean paired gain from using the extra prediction. We added eight hypothetical zero-gain observations to each group, so groups with no data start at zero. The scheduler asks only when the estimated gain exceeds the fee.
- **Testing.** We held out 48 layouts (5200–5247) and tried 13 pushes each. A shuffle with seed 812 produced 156 groups of four. Each budgeted policy could make one call per group, with no carryover. `fixed` uses the first case. `margin` waits for the first case where absolute ΔU is at or below the calibration 25th percentile. `adaptive` waits for the first case where the expected gain covers more than the fee. The always and never controls have no cap.
- **Timing.** We timed the decision, including any prediction it requested. The controller discards advice that takes more than 40 ms. None of the local calls missed that deadline here. A synchronous Python call can still block, so the time limit governs which replies we use. It cannot guarantee when the code will finish.

## Held-out routing results

Read `surface` as the visible depth features. A call adds JEPA to those inputs (`joint`). The `depth` rows start with displacement alone and add JEPA on demand (`pair`). ✓ counts completed tasks. ↻ counts checks before the first grasp.

| | JEPA | ✓ / 624 | ↻ | Net U | p95 ms |
|---|---:|---:|---:|---:|---:|
| surface_never | 0 | 623 | 225 | 0.915091 | 0.176 |
| surface_always | 624 | 622 | 224 | 0.912528 | 1.630 |
| surface_fixed | 156 | 623 | 220 | 0.914952 | 1.169 |
| surface_margin | 113 | 623 | 231 | 0.914783 | 1.099 |
| surface_adaptive | 95 | 623 | 222 | 0.915082 | 1.068 |
| depth_never | 0 | 624 | 311 | 0.915352 | 0.128 |
| depth_always | 624 | 623 | 275 | 0.913725 | 1.574 |
| depth_fixed | 156 | 624 | 306 | 0.915245 | 1.057 |
| depth_margin | 94 | 624 | 313 | 0.915105 | 1.034 |
| depth_adaptive | 87 | 623 | 282 | 0.914503 | 0.976 |

With depth features available, AMMA used 529 fewer requests than asking every time. Compared with never asking, it changed five actions and avoided three rescans. Those savings nearly covered the cost of the extra predictions.

Mean ΔU was **−0.00000860**. The paired 95% interval from resampling layouts was **[−0.000230, +0.000261]**. It spans zero. When the local model could see only displacement, the adaptive policy finished one fewer task than local control.

You can check the familiar and unseen pushes separately in `summary.json`. It also reports 128 ways of reordering the cases. The [equal-count comparison](../easyembodied/amma/matched.py) asks whether AMMA picked good moments to call. It fixes the total at 95 or 87, depending on the inputs, and tries 10,000 random allocations.

With depth features, AMMA scored 0.000382 U above the expected random allocation. The middle 95% of replay differences included zero. The runs all reuse the same cases. They tell us how much call timing matters on this stream, without adding any new physical trials.

## Can a local Fast-RUA finish in time?

Use the [local BF16 environment and checkpoint](rua-local.md). Set one available `RUA_GPU`, `RUA_PY` and `RUA_MODEL`. This step costs GPU time. The workbench never starts a worker.

```bash
CUDA_VISIBLE_DEVICES="${RUA_GPU:?}" "$sim" -B -m easyembodied.amma rua \
  --fit "$fit" --out "$out/rua" --python "${RUA_PY:?}" --model "${RUA_MODEL:?}"
"$sim" -B -S -m easyembodied.amma verify --fit "$fit" --out "$out/rua"
```

The arm keeps moving while Fast-RUA considers the two options. At tick 60 we send two wrist images, the last target estimate and the largest JEPA error available by then. The scheduler also reads the measured displacement. Fast-RUA never receives that extra number.

Calibration and testing each use 16 different layouts with six pushes apiece. In the test set the older image was 39 ticks old in 36 cases and 42 ticks old in 60 cases. The newer one was always 15 ticks old.

After 12 more ticks at 25 Hz, the controller has to decide. At tick 72 it checks the request ID, input digest, both option orders and the 480 ms wall-clock deadline. Both votes must have a clear winner and agree. Otherwise, including a missing or late reply, the arm follows the local policy. The adaptive and always-ask policies run separate simulations. When the scheduler skips a request, Fast-RUA does no work on that trial.

**None of the 96 requests finished in time.** The median wait was 5,288 ms and p95 was 6,310 ms. We ran the two BF16 passes in sequence on a shared GPU using fallback kernels. Peak allocation was 10,489 MiB. When the replies eventually arrived, 37 pairs had a tie, 15 disagreed and 44 agreed to reuse the old position.

The adaptive policy learned to make zero calls. It and the local policy both succeeded 96/96 times with 40 rescans and 0.91616 U. Asking every time gave the same physical results and cost another 0.006 per request.

What if the arm had waited for an answer? We matched late agreements to the measured outcomes and charged for the extra wait. That gave 80/96 successes and 0.69780 U. This calculation leaves the actions actually taken unchanged.

## Precompute the expensive decision

After seeing the first results, we tried preparing the expensive decisions before the arm moved. The [planner](../easyembodied/amma/plans.py) saw only aggregate gains from 432 development cases on layouts 5000–5047. We divided these into 12 groups. The three displacement ranges were below 5 mm, 5 to below 15 mm, and at least 15 mm. We split the local ΔU into four ranges at −0.02, 0 and 0.05, including the upper endpoint in each range.

For each group we presented the choices in both orders. **L** keeps the local choice. **J** runs State-JEPA and asks the trained value model. **T** runs the same predictor and uses the previously calibrated 6.5508× cutoff. If the answers differ or the group is empty, the controller keeps L.

The prompt already tells the model how to calculate the score. Divide each group’s total gain by the number of cases plus eight, then subtract the cost of a call. A local table can do that arithmetic, so we included it as a baseline.

The gateway offered five Qwen text models. We ranked them on 216 other development cases (5048–5071), using mean utility across the two sensor settings. A model qualified only if both orders gave valid plans in both settings. We picked the Qwen model before testing any new layout and used DeepSeek V4.1 Flash for comparison. The names in the table are aliases reported by the gateway.

| Endpoint | Dev U | Full · L/J/T | Drift · L/J/T | Disputed bins / 24 |
|---|---:|---|---|---:|
| deepseek-v4.1-flash | 0.9166700 | LLLLLLLLLLLL | LLLLLLJJLLLL | 0 |
| qwen3.8-27b | 0.9166700 | LLLLLLLLLLLL | LLLLLLJJLLLL | 2 |
| qwen3.8-flash-next | 0.9166355 | LLLLLLJTLLJL | LLLLLLJJLLLJ | 2 |
| qwen2.5-14B | 0.9164408 | LLLLLLLLLLLL | LLLLLLLJLLLL | 6 |
| qwen3-32b | — | — | — | — |
| qwen3-8b | — | — | — | — |

After the six one-shot format probes and before the 24 planning requests, we adjusted parsing uniformly to accept one empty thinking-template delimiter preceding the JSON. No attempts were repeated. Nonempty explanations and multiple arrays still failed validation. Probe choices did not enter ranking. A model revision from its probe was required. The current probe command uses that adjusted parser.

Under the rule we set before testing, Qwen3.8-27B finished first among the eligible Qwen models and tied DeepSeek. That ranking covers this structured task on this gateway.

We charged for JEPA calls in the original ranking and left out the one-time cost of preparing a table. In a later check, spreading that cost over 216 decisions per sensor setting put Flash-Next (0.916526) ahead of 27B (0.916435). At 832 decisions, 27B led by only 0.00000212 on the development set. We kept the original model selection. The transfer results below include the preparation cost.

Qwen3-32B and 8B failed the format check on the probe and on all four planning requests each. The fallback rows show the local actions that ran and include the failed request costs. They cannot tell us how well either model would have chosen an action.

### New layouts

[Transfer code](../easyembodied/amma/transfer.py) uses 64 unseen layouts (6000–6063) × 13 pushes. Cells show **successes out of 832 / JEPA calls / rescans / net U**. Each plan pays two requests at 0.005 each plus 0.004 per second of preparation, amortized over 832 decisions. The one-in-four cap applies to the gated policies. Multiple plans can be scored on the same two measured outcomes.

| Method | Full depth features | Drift only |
|---|---|---|
| Local | 827 / 0 / 389 / 0.906740 | 831 / 0 / 560 / 0.908712 |
| Always JEPA | 817 / 832 / 361 / 0.892464 | 830 / 832 / 461 / 0.908989 |
| Empirical | 818 / 113 / 346 / 0.895104 | 831 / 141 / 497 / 0.910778 |
| DeepSeek | 827 / 0 / 389 / 0.906703 | 831 / 141 / 497 / 0.910719 |
| Qwen3.8-27B | 827 / 0 / 389 / 0.906678 | 831 / 141 / 497 / 0.910718 |
| Qwen3.8-Flash-Next | 819 / 111 / 349 / 0.896401 | 830 / 207 / 510 / 0.908484 |
| Qwen2.5-14B | 827 / 0 / 389 / 0.906699 | 831 / 120 / 508 / 0.910398 |

With full depth features, the selected Qwen plan kept every local decision. Preparing the table reduced utility by 0.000062.

When the arm knew only how far the cup had moved, the plan saved 63 rescans without losing a success. Net ΔU was +0.002006, with a paired 95% interval across layouts of [+0.001589, +0.002424]. **The local table, DeepSeek and Qwen chose the same action in every one of those cases.** Before preparation costs, each scored 0.910778. The scheduling rule alone can explain the gain.

### How stable was the choice?

[Order replay](../easyembodied/amma/sensitivity.py) keeps the original model choice and outcomes fixed. On 2,000 shuffled orders of the same 216 development cases, **Qwen3.8-27B** led the eligible Qwen models 1,030 times, Flash-Next 962 and 14B eight. Sharing plan preparation across 216 uses changed these counts to 387, 1,575 and 38. Across 832 uses they were 895, 1,093 and 12. The apparent winner depends on the budget and order.

In the separate 832-case drift transfer replay, the frozen 27B plan's net gain vs local ranged from +0.001413 to +0.002220. This post-hoc range describes order variation, with timely advice assumed. It is neither a confidence interval nor additional physical evidence. The standard library uses seed 27911. The optional `--rng numpy` uses another sequence, giving 1,072, 917 and 11 wins before preparation. Use a new directory for each version.

```bash
python3 -B -S -m easyembodied.amma.sensitivity --cpu "$out/cpu" \
  --fit "$fit" --planning "$out/planning" --out "$out/sensitivity"
```

### Online timing check

For the [live test](../easyembodied/amma/live.py) we used eight more cases on four layouts (6100–6103). At tick 60 both models got the displacement, the age of each wrist image and the JEPA summary. Each returned 8/8 valid replies. **None arrived within 480 ms.** The arm followed its local decision every time.

Median and p95 latency were 1,791 and 8,502 ms for Qwen3.8-27B, and 2,017 and 8,447 ms for DeepSeek. Network and service load affect both. Eight trials can’t establish which provider is faster.

### Optional network procedure

The default workbench and verifiers never contact a provider. The three commands below marked `--allow-api` send requests and may cost money. Use only with authorization. Supply `EASYEMBODIED_FLASH_BASE_URL` (HTTPS gateway ending in `/v1`) and `EASYEMBODIED_FLASH_API_KEY` in the calling process via a secret manager. Keep them outside the checkout, terminal history, examples and logs. The shared [TLS transport](../inference/deepseek_client.py) handles both vendors. [Remote adapter](../easyembodied/amma/remote.py) · [Study configuration](../examples/amma-planning.json).

```bash
plan_run() {
  "$sim" -B -m easyembodied.amma.planning "$@" --fit "$fit" --cpu "$out/cpu" \
    --out "$out/planning" --workers 4
}

plan_run probe --allow-api
plan_run plan --allow-api
plan_run transfer
plan_run live --allow-api
plan_run verify
```

If you already have the run, set the paths and use only `plan_run verify`. It rebuilds the plans from saved replies, checks the source and the frozen records, then recomputes the decisions, fees and paired statistics. Calling the service again can give different replies and latencies.

We queried the model catalog once, then made 46 generation attempts. These included 6 format probes, 24 planning requests and 16 live requests. The default design allows up to 24 live requests depending on which model qualifies. There are no automatic retries.

The service receives only simulation summaries or numerical cues. Logs retain parsed choices, deployment IDs, timing, token counts and hashes. The client discards raw replies, reasoning text, headers, images and credentials.

## Reuse the evidence

The [workbench](phase4.md) explains `--gate`, `--plan` and `--study`. Compare **Adaptive call** and **Saved plan** with the local recommendation. Find the command that changed after the second prediction. Each interactive example starts with one available call. Use the full study to compare budgets. The [tests](../easyembodied/tests/test_planning.py) use synthetic replies and run offline.
