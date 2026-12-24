"""Compact bilingual tables for the optional evidence viewer. No UI dependencies."""
from .study import ARMS, FORCES

NAMES = {"blind": ["No forecast", "隐藏预测"], "capped": ["Peak capped at 6", "峰值截到 6"],
         "uncapped": ["Full peak", "完整峰值"], "surface": ["Surface drift", "近期表面位移"],
         "reuse": ["Reuse now", "此刻沿用"], "inspect": ["Rescan now", "此刻复测"],
         "visual": ["Drift > 8 mm", "位移 > 8 mm"], "jepa": "JEPA > 1×"}
CONDITION = ["Input", "模型输入"]
SUCCESS = ["Success", "成功"]
CHECKS = ["Rescan now", "立即复测"]


def cards(summary, records):
    n, layouts, clipped = summary["cases"], summary["layouts"], summary["clipped"]
    votes, methods = summary["all"]["votes"], summary["all"]["methods"]
    resources = summary["resources"]
    distinct = resources["distinct_inputs"]
    diff = summary["contrasts"]["uncapped-capped"]
    first = summary["contrasts"]["uncapped-blind"]
    changed = len(diff["changed"])
    lo, hi = [round(x * 100, 1) for x in first["success_95"]]
    table = []
    table.append(dict(
        title=["Does the order of the choices matter?", "调换选项顺序，模型还选同一个动作吗？"],
        note=[f"{layouts} new layouts × 3 forces. All prompts use the same two old wrist views and target per snapshot. The surface prompt omits JEPA.",
              f"{layouts} 个新布局，各 3 档推力。同一快照的四组提示共用两张旧腕图和旧目标。表面位移组隐藏 JEPA。"],
        columns=[CONDITION, ["Distinct inputs", "不同输入"], ["Rescan · second", "复测在后时选它"],
                 ["Rescan · first", "复测在前时选它"], ["Agree", "同票"], ["Any tie", "含平票"],
                 ["Fallback", "回退"]],
        rows=[[NAMES[k], resources["by_arm"][k]["distinct_inputs"], v["normal_inspect"],
               v["reverse_inspect"], f'{v["raw_agreed"]}/{n}', v["any_tie"], v["fallback"]]
              for k in ARMS for v in [votes[k]]],
        caption=[f"Counts use all {n} snapshots. A tied ballot takes the first option in the raw count. Any tie or split triggers fallback to reuse.",
                 f"票数按全部 {n} 个快照统计。原始计数中，单轮打平先取首项。任意一轮打平或两轮分歧都回退到沿用。"]))
    table.append(dict(
        title=["Did asking for a rescan change the outcome?", "复测改变了结局吗？"],
        note=[f"Fresh GPU votes scored offline on {2*n} MuJoCo continuations from {n} paired starts. Rescues and losses are relative to reusing the old estimate at tick 72.",
              f"新跑的 GPU 投票离线匹配 {n} 个快照的 {2*n} 条 MuJoCo 分支。挽回与误伤均以第 72 帧沿用旧杯位为参照。"],
        columns=[["Method", "方法"], SUCCESS, CHECKS, ["Later checks", "后续复测"], ["Rescued", "挽回"], ["Lost", "误伤"],
                 ["Rescans on successes", "本可成功仍复测"], "U"],
        rows=[[NAMES[k], f'{m["successes"]}/{n}', m["inspections"], m["later_fine_checks"], m["rescues"], m["harms"],
               m["checks_on_success"], f'{m["mean_u"]:.4f}'] for k in NAMES for m in [methods[k]]],
        caption=[f"Full peak minus no forecast, paired success difference {100*first['delta_success']:+.1f} pp. Layout bootstrap 95% interval [{lo}, {hi}] pp. U excludes GPU wait.",
                 f"完整峰值与隐藏预测的配对成功率差为 {100*first['delta_success']:+.1f} 个百分点。按布局重采样的 95% 区间为 [{lo}, {hi}] 个百分点。效用 U 未扣除 GPU 等待。"]))
    table.append(dict(
        title=["What does clipping hide?", "峰值截断会遮住什么？"],
        note=[f"{clipped}/{n} peaks exceeded six. Restoring those values changed {changed} final actions. A large error alone cannot tell us which branch will succeed.",
              f"{n} 例中有 {clipped} 例峰值超过 6。恢复完整峰值改变了 {changed} 次最终动作。仅凭误差大小无法确定哪个分支会成功。"],
        columns=[["Layout", "布局"], ["Force (N)", "推力 (N)"], ["Peak", "峰值"],
                 ["Drift (mm)", "位移 (mm)"], ["Capped vote", "截断后决定"], ["Full vote", "完整值决定"],
                 ["Reuse / rescan", "沿用 / 复测结局"]],
        rows=[_example(r) for r in records[:len(FORCES)]],
        caption=["First registered layout. The three forces share old views. Force labels are for scoring only. The last column shows both measured outcomes.",
                 "展示预登记的首个布局。三档推力共用旧腕图，推力标签只用于评估。最后一列列出实测的两个分支结局。"]))
    times = resources["pair_ms"]
    table.append(dict(
        title=["How long did the votes take?", "双序投票花了多久？"],
        note=[f"{resources['uses']} uses, {distinct} distinct requests, {resources['reused']} reuses. Timed once per distinct request, serial BF16 on {resources['worker']['device']}.",
              f"{resources['uses']} 次使用中有 {distinct} 个不同请求，复用 {resources['reused']} 次。每个不同请求计时一次，在 {resources['worker']['device']} 上串行运行 BF16。"],
        columns=[["Forwards", "前向次数"], ["Median ms", "中位毫秒"], ["p95 ms", "p95 毫秒"],
                 ["> 40 ms", "超过 40 毫秒"], ["Peak MiB", "峰值 MiB"], ["Reserved MiB", "保留 MiB"]],
        rows=[[resources["measured_forwards"], round(times["median_ms"], 1), round(times["p95_ms"], 1),
               f'{times["over_40ms"]}/{distinct}', resources["peak_mib"], resources["peak_reserved_mib"]]],
        caption=["Pair times include prompt preparation and synchronized inference. Loading, two warmups and transport are excluded. One control tick is 40 ms.",
                 "双序耗时包含提示处理与推理同步，不含加载、两次预热及传输。一个控制周期为 40 毫秒。"]))
    return dict(title=["Fast-RUA · Inputs", "Fast-RUA 输入消融"], cards=table)


def _example(row):
    def choice(arm):
        vote = row["votes"][arm]
        if vote["reason"] != "agreed":
            return ["Fallback", "回退"]
        return ["Rescan", "复测"] if vote["action"] == "inspect" else ["Reuse", "沿用"]

    results = [row["outcomes"][k]["ok"] for k in ("reuse", "inspect")]
    return [row["layout"], row["force_n"], f'{row["peak"]:.3f}', f'{row["displacement_mm"]:.1f}',
            choice("capped"), choice("uncapped"),
            [" / ".join("Pass" if ok else "Miss" for ok in results),
             " / ".join("成功" if ok else "失败" for ok in results)]]
