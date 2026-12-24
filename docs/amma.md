# EasyEmbodied Lab · AMMA and the price of another prediction

**Author ZZH** · [简体中文](amma.zh-CN.md) · [Workbench](phase4.md) · [Panda value models](intervention.md)

Adaptive Multi-Model Agent (AMMA) is an optional research method. Its first question is narrow. A grasp policy can act now, or spend part of a fixed budget on new model evidence. **Does that request change the decision enough to pay for itself?** On the primary panel the answer is inconclusive. The platform also runs [video prediction](jepa-study.md), [Fast-RUA input tests](rua-study.md) and [SmolVLA control](vla-study.md) independently.

## Reproduce a local routing study

First complete the full [paired Panda study](intervention.md). Keep `sim` and `root` in that shell. Each new run uses a fresh directory. No GPU or API is needed for this section. Preserve the association between `fit` and the results.

```bash
export CUDA_VISIBLE_DEVICES="" OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
fit="$root/fit"
out=$(mktemp -d "$EMBODIED_DATA/amma.XXXXXXXX")
"$sim" -B -m easyembodied.amma cpu --fit "$fit" --out "$out/cpu" --workers 4
"$sim" -B -S -m easyembodied.amma verify --fit "$fit" --out "$out/cpu"
"$sim" -B -S -m easyembodied.amma.matched --study "$out/cpu" --out "$out/matched"
```

[Configuration](../examples/amma.json) · [Fork](../easyembodied/amma/opportunity.py) · [Gate](../easyembodied/amma/routing.py) · [Verifier](../easyembodied/amma/verify.py)

At tick 72 the robot receives the same observation in every condition. A cheap value network predicts ΔU, the utility of inspecting minus reusing. The selector can request the last 19 **realized** errors of a three-step State-JEPA forecast. The CPU re-encodes the causal history on demand and passes the uncapped peak to a second value network. Skipping that request runs no predictor. The [video encoder](jepa-study.md) is a separate experiment. Every branch uses the same saved high-level plan and the same controller. No VLA, online language model or RL policy is active in this comparison.

We seal the action before measuring both complete futures. Utility starts at one for success and zero for failure. We charge 0.004 per simulated second (64 seconds on failure), 0.025 for the initial rescan, 0.005 per realignment and 0.04 per violation. A State-JEPA request adds 0.001 plus 0.004 times the pooled median extra seconds on calibration, totaling 0.00100382742 here. These are assumed utility costs. The workbench displays each branch's physical utility before model fees. The tables here include fees.

- Calibration uses 72 layouts (5000–5071), nine pushes each. Estimate the mean paired gain of following the extra model in each 2 mm displacement bin, with eight zero-gain pseudo-observations. An empty bin has zero estimated gain. Ask when the gain exceeds the fee.
- Test on 48 disjoint layouts (5200–5247), 13 pushes each. Shuffle with seed 812 and form 156 consecutive groups of four. Each constrained policy gets a separate one-request allowance per group. No carry. `fixed` uses the first slot, `margin` the first absolute ΔU at or below the calibration 25th percentile, `adaptive` the first profitable slot. The always and never controls are unrestricted.
- The timer covers the current selection, including any forecast. After 40 ms discard the additional advice. No local misses were observed. A synchronous Python call can overrun. This measures a retirement rule and offers no hard timing guarantee.

## Held-out routing results

`surface` uses visible depth features and adds `joint` on request. `depth` uses only displacement magnitude and adds `pair`. ✓ counts successful episodes, ↻ counts initial rescans.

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

AMMA with depth features changed five actions relative to never requesting the model. Three fewer rescans offset most of the query fee. Mean ΔU was **−0.00000860**, with a paired layout-bootstrap 95% interval of **[−0.000230, +0.000261]**. It used 529 fewer requests than always asking. With only displacement the adaptive policy lost one success to the local baseline. Report both.

`summary.json` includes earlier and unseen pushes plus 128 reordered replays. The optional [equal-count comparison](../easyembodied/amma/matched.py) reallocates exactly 95 or 87 recorded calls over 10,000 schedules. The depth-feature policy beat expected random allocation by 0.000382 U. The central 95% of replay gaps included zero. These replays measure sensitivity to allocation on a fixed stream and add no independent trials.

## Can a local Fast-RUA finish in time?

Use the [local BF16 environment and checkpoint](rua-local.md). Set one available `RUA_GPU`, `RUA_PY` and `RUA_MODEL`. This step costs GPU time. The workbench never starts a worker.

```bash
CUDA_VISIBLE_DEVICES="${RUA_GPU:?}" "$sim" -B -m easyembodied.amma rua \
  --fit "$fit" --out "$out/rua" --python "${RUA_PY:?}" --model "${RUA_MODEL:?}"
"$sim" -B -S -m easyembodied.amma verify --fit "$fit" --out "$out/rua"
```

On separate calibration and test panels of 16 layouts × six forces each, the request starts at tick 60. The input contains two wrist views (the older view was 39 ticks old on 36 test cases and 42 on 60, the newer view was 15 ticks old), the existing target estimate and the **then available** JEPA peak. The call gate uses observed drift. The model does not receive that extra drift measurement. The arm advances twelve steps at 25 Hz. At tick 72 we check identity, input digest, both reversed menus, strict agreement and a 480 ms wall-clock deadline. A tie, conflict, missing response or timeout keeps the local action. Adaptive and always-ask routes run separate physical forks. A skipped request does no advisor work.

**0/96** always-ask responses met the deadline. The median was 5,288 ms, p95 6,310 ms and peak allocation 10,489 MiB. Serial BF16 inference used the fallback kernels on a shared GPU. Eventual replies contained 37 ties, 15 disagreements and 44 strict votes for reuse. Local and adaptive both completed 96/96 with 40 rescans and 0.91616 U. Adaptive learned to make zero calls. Always asking retained the same physical result and paid 0.006 per request. Charging extra waiting and using eventual consensus on the measured branches gave 80/96 and 0.69780 U. That last row is retrospective. The committed action stays unchanged.

## Precompute the expensive decision

We designed this follow-up **after** the first routing panel. The [planner](../easyembodied/amma/plans.py) sees only aggregate gains in 12 contexts from 432 development cases, layouts 5000–5047. Cross drift bands below 5 mm, 5 to below 15 mm and at least 15 mm with four local ΔU bands ending at −0.02, 0, 0.05 and infinity. Within each band the upper bound is inclusive for ΔU. Each model sees both menu orders. L keeps the local action. J buys a fresh State-JEPA window and uses the learned value head. T buys a window and uses the earlier JEPA cutoff of 6.5508×. Disagreement or empty bins keep L.

The prompt supplies the rule explicitly. Divide each total gain by count plus eight and subtract the query fee. **A deterministic table can do this calculation without any API.** We compare against that table. We rank the five Qwen text endpoints available in this gateway on 216 further development examples (5048–5071), averaging utility over both sensor settings. A candidate needs valid plans in both directions for both settings. We locked the chosen Qwen before measuring any new test layout. The baseline was DeepSeek V4.1 Flash. These IDs are the gateway's reported model aliases.

| Endpoint | Dev U | Full · L/J/T | Drift · L/J/T | Disputed bins / 24 |
|---|---:|---|---|---:|
| deepseek-v4.1-flash | 0.9166700 | LLLLLLLLLLLL | LLLLLLJJLLLL | 0 |
| qwen3.8-27b | 0.9166700 | LLLLLLLLLLLL | LLLLLLJJLLLL | 2 |
| qwen3.8-flash-next | 0.9166355 | LLLLLLJTLLJL | LLLLLLJJLLLJ | 2 |
| qwen2.5-14B | 0.9164408 | LLLLLLLLLLLL | LLLLLLLJLLLL | 6 |
| qwen3-32b | — | — | — | — |
| qwen3-8b | — | — | — | — |

After the six one-shot format probes and before the 24 planning requests, we adjusted parsing uniformly to accept one empty thinking-template delimiter preceding the JSON. No attempts were repeated. Nonempty explanations and multiple arrays still failed validation. Probe choices did not enter ranking. A model revision from its probe was required. The current probe command uses that adjusted parser.

Qwen3.8-27B led the eligible Qwen candidates by this criterion. It tied DeepSeek. This is a small structured decision task, with no claim about general language ability. The registered development ranking charges for JEPA calls and excludes the one-time planning expense. In a post-hoc check, spreading preparation across just 216 decisions per view puts Flash-Next (0.916526) ahead of 27B (0.916435). At 832 decisions 27B leads by just 0.00000212 on development. This sensitivity does not change the locked selection. The transfer table includes preparation. Qwen3-32B and 8B failed the response contract on the probe and all four attempts. Their recorded fallback rows retain the local action and still pay the planning costs. We exclude them from model comparisons.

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

The primary follow-up with full features kept every local action. Qwen lost 0.000062 U to preparation. With only drift, the selected Qwen avoided 63 rescans with no change in success. Net ΔU versus local was +0.002006, paired 95% layout interval [+0.001589, +0.002424]. **The empirical rule and DeepSeek chose exactly the same actions as Qwen on the drift panel.** All three had operating U 0.910778 before plan preparation. The measured benefit is consistent with the routing calculation alone.

### How stable was the choice?

[Order replay](../easyembodied/amma/sensitivity.py) keeps the original model choice and outcomes fixed. On 2,000 shuffled orders of the same 216 development cases, **Qwen3.8-27B** led the eligible Qwen models 1,030 times, Flash-Next 962 and 14B eight. Sharing plan preparation across 216 uses changed these counts to 387, 1,575 and 38. Across 832 uses they were 895, 1,093 and 12. The apparent winner depends on the budget and order.

In the separate 832-case drift transfer replay, the frozen 27B plan's net gain vs local ranged from +0.001413 to +0.002220. This post-hoc range describes order variation, with timely advice assumed. It is neither a confidence interval nor additional physical evidence. The standard library uses seed 27911. The optional `--rng numpy` uses another sequence, giving 1,072, 917 and 11 wins before preparation. Use a new directory for each version.

```bash
python3 -B -S -m easyembodied.amma.sensitivity --cpu "$out/cpu" \
  --fit "$fit" --planning "$out/planning" --out "$out/sensitivity"
```

### Online timing check

[Live code](../easyembodied/amma/live.py) used eight other opportunities from four layouts (6100–6103). Each endpoint received the same motion magnitude, image ages and current JEPA summary at tick 60. Both answered correctly formatted requests 8/8 times. **Neither delivered any usable answer by 480 ms.** Qwen3.8-27B p50/p95 were 1,791/8,502 ms. DeepSeek p50/p95 were 2,017/8,447 ms. The physical policy always kept the local action. Latency depends on network and service load. Eight observations are insufficient to rank providers.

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

For an existing study run only `plan_run verify` with matching paths. The verifier recompiles the stored plans, checks sources and frozen evidence, recomputes decisions, fees and paired statistics. Network replies and wall times cannot be regenerated exactly. This run made one catalog lookup and 46 generation attempts (6 format probes, 24 planning, 16 live). At most 24 live attempts are possible in the default design, depending on the selected candidate. There are no automatic retries. The prompts contain synthetic aggregates or numeric simulation cues only. Logs keep parsed choices, deployment identifiers, timing, token counts and hashes. No raw text, private reasoning, headers, images or credentials are needed.

## Reuse the evidence

[Workbench instructions](phase4.md) cover `--gate`, `--plan` and `--study`. Try the adaptive and saved-plan examples, look at the local choice and check whether the second model changed what the arm did. Each interactive request starts with a fresh single allowance. Use the stream results above for budget comparisons. [The tests](../easyembodied/tests/test_planning.py) use fabricated protocol messages and no network.
