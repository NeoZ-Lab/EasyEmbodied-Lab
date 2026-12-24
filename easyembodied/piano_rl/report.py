"""Equal-weight per family. Repeated actors and conditions do not add test families."""
from __future__ import annotations

from collections import defaultdict
from statistics import fmean

import numpy as np

from ..config import require
from ..pianobc.report import _interval


def _mean(values):
    clean = [x for x in values if x is not None]
    return fmean(clean) if clean else None


def _timing(x):
    return dict(n=len(x), median_ms=float(np.median(x)) if x else None,
                p95_ms=float(np.quantile(x, .95)) if x else None,
                over_40_ms=sum(t > 40 for t in x))


def _summarize(rows, draws):
    by_method = defaultdict(list)
    for r in rows:
        by_method[r["name"].split("-")[0]].append(r)
    families = sorted({r["family"] for r in rows})
    reference = {r["case"]: r for r in by_method["gru"]}
    outcomes, means = {}, {}
    for name, values in by_method.items():
        groups = [[r["f1"] for r in values if r["family"] == f] for f in families]
        require(len({len(g) for g in groups}) == 1 and groups[0], "Unbalanced families")
        means[name] = np.asarray([fmean(g) for g in groups])
        worse, better, changed, no_gain, harm, rescued = [], [], 0, 0, 0, 0
        for r in values:
            base = reference[r["case"]]
            modified = base["action_sha256"] != r["action_sha256"]
            sign = r["f1"] - base["f1"]
            label = [r["case"], r["name"]]
            if sign > 0:
                better.append(label)
            if sign < 0:
                worse.append(label)
            changed += int(modified)
            no_gain += int(modified and sign <= 0)
            harm += int(base["ok"] and not r["ok"])
            rescued += int(r["ok"] and not base["ok"])
        totals = {key: sum(r[key] for r in values) for key in
                  ("delay_count", "delay_age_two", "delay_release", "ok", "tp", "fp", "fn", "fall", "opportunities", "kept", "release",
                   "edits", "release_clean", "suppressed", "stuck")}
        details = {k: fmean(r["f1"] for r in values if r["name"] == k)
                   for k in sorted({r["name"] for r in values})}
        outcomes[name] = dict(n=len(values), f1=float(means[name].mean()), ci95=_interval(means[name], draws),
                              by_seed=details, **totals,
                              timing_ms=_mean(r["timing"] for r in values),
                              release_mae_ms=_mean(r["release_mae_ms"] for r in values),
                              reentry_ms=_mean(r["reentry"] for r in values),
                              reentries=sum(r["reentry"] is not None for r in values),
                              max_tilt_deg=max(r["tilt"] for r in values),
                              decision=_timing([v for r in values for v in r["timing_ms"]]),
                              gate_ticks=_timing([v for r in values for v in r["gate_ms"]]),
                              changed=changed, changed_without_f1_gain=no_gain, wins=better,
                              losses=worse, harmed=harm, rescued=rescued)
    for name, vals in outcomes.items():
        delta = means[name] - means["gru"]
        vals["vs_gru"] = dict(mean=float(delta.mean()), ci95=_interval(delta, draws))
    for key in ("expert", "clock", "rule"):
        delta = means["ppo"] - means[key]
        outcomes["ppo"]["vs_" + key] = dict(mean=float(delta.mean()), ci95=_interval(delta, draws))
    return outcomes


def build(rows):
    families = len({r["family"] for r in rows})
    draws = np.random.default_rng(9024).integers(0, families, (5000, families))
    return dict(n=len({r["case"] for r in rows}), episodes=len(rows), families=families,
                ticks=sum(r["end"] for r in rows), all=_summarize(rows, draws),
                by_panel={p: _summarize([r for r in rows if r["panel"] == p], draws)
                          for p in sorted({r["panel"] for r in rows})},
                by_step={str(n): _summarize([r for r in rows if r["step"] == n], draws)
                         for n in sorted({r["step"] for r in rows})})


def cards(summary):
    r = summary["test"]
    m = r["all"]
    labels = dict(gru=["Frozen GRU", "冻结 GRU"], expert=["Expert", "规则专家"],
                  clock=["Age rule", "时钟规则"], rule=["Contact rule", "接触规则"],
                  ppo=["GRU + PPO", "GRU + PPO"])
    fields = ["clean", "jam", "drop", "mixed"]
    result = [[label, f'{m[k]["ok"]}/{m[k]["n"]}', f'{m[k]["f1"]:.5f}',
               *[f'{r["by_panel"][panel][k]["f1"]:.5f}' for panel in fields]]
              for k, label in labels.items()]
    detail = [[labels[k], v["opportunities"], v["release"], v["edits"], v["release_clean"],
               len(v["wins"]), len(v["losses"]), f'{v["decision"]["p95_ms"]:.3f}']
              for k in ("gru", "clock", "rule", "ppo") for v in [m[k]]]
    ppo = m["ppo"]
    delta = ppo["vs_gru"]
    low, high = delta["ci95"]
    return dict(title=["G1 · PPO", "G1 · 强化学习"], cards=[dict(
        title=["Should the robot press again after a missed command?", "上一帧指令丢失，还要再按吗？"],
        note=[f'{r["families"]} previously studied held-out families, {r["n"]} stress cases, '
              f'{r["episodes"]} fresh MuJoCo episodes. F1 uses measured physical contacts.',
              f'{r["families"]} 个已研究的留出家族，{r["n"]} 个压力条件，'
              f'{r["episodes"]} 个新 MuJoCo 回合。F1 依据实测琴键起音。'],
        columns=[["Method", "方法"], ["Passed", "通过"], "F1", ["Clean", "正常"],
                 ["Jam", "阻塞"], ["Dropped", "丢指令"], ["Mixed", "混合"]], rows=result,
        caption=[f'PPO minus GRU ΔF1 {delta["mean"]:+.5f} [{low:+.5f}, {high:+.5f}]. '
                 '95% interval resamples families after pooling seeds. The rule baselines have the same opportunities.',
                 f'PPO 相对 GRU 的 ΔF1 为 {delta["mean"]:+.5f} [{low:+.5f}, {high:+.5f}]。'
                 '先汇总训练种子，再按家族重采样计算 95% 区间。规则对照有相同的决定机会。']), dict(
        title=["What did the gate actually change?", "干预真正改变了什么？"],
        note=["One decision per key slot at most. Keep the frozen requests, or suppress that key until the next slot.",
              "每格最多决策一次。可保留原策略，也可停止本键的后续请求，直到下一格。"],
        columns=[["Method", "方法"], ["Opportunities", "机会"], ["Release", "取消"], ["Edited ticks", "改写帧"],
                 ["Clean-slot edits", "未施扰格取消"], ["F1 up", "F1 提高"], ["F1 down", "F1 降低"],
                 ["CPU p95 ms", "CPU p95 毫秒"]], rows=detail,
        caption=["Each fitted seed runs every condition. F1 wins and losses compare with the frozen GRU. "
                 "Timers include the GRU on every scored tick. Aggregate counts pool the actors.",
                 "每个训练种子运行所有条件，逐例与原 GRU 比较 F1。计时包含各帧 GRU，计数按全部种子汇总。"]),
        _deferred(summary["deferred"])])


def _deferred(data):
    rows = []
    for key, label in (("gru", "GRU"), ("clock", ["Age rule", "时钟规则"]),
                       ("rule", ["Contact rule", "接触规则"]), ("ppo", "PPO"),
                       ("masked", ["PPO · edge masked", "PPO · 屏蔽接触记忆"])):
        a, b = (data["by_panel"][p][key] for p in ("delayed_lock", "delayed_drop"))
        rows.append([label, f'{a["delay_age_two"]+b["delay_age_two"]}/{a["n"]+b["n"]}',
                     a["delay_release"], b["delay_release"], f'{a["f1"]:.5f}', f'{b["f1"]:.5f}'])
    return dict(title=["Can a clock alone tell both faults apart?", "只读时钟能区分两种故障吗？"],
                note=["Defer the gate to age two. A two-tick blockade needs another press. "
                      "A drop after a measured strike risks a duplicate.",
                      "将最早决策推迟到第 2 个偏移帧。前两帧被阻塞时需要补按，已触发后丢指令时再按可能重复。"],
                columns=[["Method", "方法"], ["Age 2", "偏移 2 帧"], ["Jam releases", "阻塞取消"],
                         ["Drop releases", "丢指令取消"], ["Jam F1", "阻塞 F1"], ["Drop F1", "丢指令 F1"]],
                rows=rows, caption=["A separate timing diagnostic reuses the same families. "
                                     "Masking removes one input from the PPO head only.",
                                     "单独的时机诊断使用相同的留出家族。屏蔽只在推理时去掉 PPO 头的一个输入。"])
