"""Bilingual evidence cards from a frozen order-calibration study."""
from .plan import ARMS, FORCES

INPUT = ["Input", "输入"]
NAMES = dict(uncapped=["Full JEPA peak", "完整 JEPA 峰值"], surface=["Visible drift", "可见表面位移"],
             blind=["Earlier views only", "仅早期腕图与估计"])
METHODS = {
    "reuse": ["Reuse now", "此刻沿用"], "inspect": ["Rescan now", "此刻复测"],
    "visual": ["Drift > 8 mm", "位移 > 8 mm"], "visual_fit": ["Fitted drift rule", "校准位移规则"],
    "jepa": ["JEPA > 1×", "JEPA > 1 倍"], "jepa_fit": ["Fitted JEPA rule", "校准 JEPA 规则"],
    "uncapped_strict": ["Peak · strict agreement", "峰值 · 严格同票"],
    "uncapped_mean_05": ["Peak · mean > 0.5", "峰值 · 均值 > 0.5"],
    "uncapped_mean_fit": ["Peak · fitted mean", "峰值 · 校准均值"],
    "surface_mean_fit": ["Drift · fitted mean", "位移 · 校准均值"],
    "blind_mean_fit": ["Earlier views · fitted mean", "旧腕图 · 校准均值"],
}


def _cut(x):
    return ["Always rescan", "每次复测"] if x == -1 else f"{x:.4f}"


def cards(summary):
    methods, orders = summary["all"]["methods"], summary["all"]["orders"]
    resources = summary["resources"]
    pairs = resources["distinct_inputs"]
    timing = resources["pair_ms"]
    primary = summary["contrasts"][summary["primary"]]
    lo, hi = primary["u95"]
    n, layouts = summary["cases"], summary["layouts"]
    gain = primary["delta_u"]
    fit = summary["calibrated"]
    table = []
    table.append(dict(
        title=["Did the fitted rule learn when to rescan?", "校准后学会了何时复测吗？"],
        note=[f"Fit once on 36 earlier cases. Test on {layouts} new layouts × 5 forces. Average two rescan preference scores, then compare with a fixed or fitted cutoff.",
              f"只用先前 36 例拟合。在 {layouts} 个新布局、每个布局 5 档推力上测试。把两轮复测偏好分数取平均，再与固定或拟合阈值比较。"],
        columns=[INPUT, ["Cutoff", "阈值"], ["Dev checks", "开发集复测"], ["Fixed 0.5 passes", "固定 0.5 成功"],
                 ["Fitted checks", "拟合后复测"], ["Fitted passes", "拟合后成功"]],
        rows=[[NAMES[a], _cut(c["threshold"]), f'{c["checks"]}/36', f'{methods[a+"_mean_05"]["successes"]}/{n}',
               methods[a+"_mean_fit"]["inspections"], f'{methods[a+"_mean_fit"]["successes"]}/{n}']
              for a in ARMS for c in [fit[a + "_mean"]]],
        caption=[f"Full peak, fitted minus 0.5. ΔU {gain:+.5f}, paired 95% interval [{lo:.5f}, {hi:.5f}] by layout. An always-rescan result needs no model at deployment.",
                 f"完整峰值组，拟合阈值减去 0.5 的 ΔU 为 {gain:+.5f}，按布局配对的 95% 区间为 [{lo:.5f}, {hi:.5f}]。每次复测的策略无需部署模型。"]))
    table.append(dict(
        title=["How much does the first option matter?", "把复测放在第一项影响多大？"],
        note=[f"Counts over {n} snapshots. Each order gets a separate forward pass per distinct input. A tied raw ballot selects the first option.",
              f"统计 {n} 个快照。每种不同输入按两个选项顺序分别前向。单轮平票时，原始票取首项。"],
        columns=[INPUT, ["Rescan second", "复测在后时选它"], ["Rescan first", "复测在前时选它"],
                 ["Split", "分歧"], ["Any tie", "含平票"], ["Strict fallback", "严格回退"],
                 ["Split after single-order fits", "单序各自校准后分歧"]],
        rows=[[NAMES[a], o["normal_inspect"], o["reverse_inspect"], o["raw_split"], o["tied"],
               o["strict_fallback"], o["fitted_single_disagree"]] for a in ARMS for o in [orders[a]]],
        caption=["Strict agreement rejects any tie or split and keeps the old target. Swapping the two scores leaves their mean unchanged. This symmetry alone cannot guarantee good decisions.",
                 "严格同票遇到平票或分歧便沿用旧目标。调换两个分数不改变均值，但这种对称性不能保证决策正确。"]))
    table.append(dict(
        title=["Does the average beat a single order?", "双序平均优于只看一个顺序吗？"],
        note=["Each cell shows successes / immediate checks. Each single-order fit uses the same 36 development cases and threshold search as the fitted mean.",
              "每格为成功次数 / 立即复测次数。两个单序策略分别使用与双序平均相同的 36 个开发案例和阈值搜索方法。"],
        columns=[INPUT, ["Reuse first", "沿用在前"], ["Rescan first", "复测在前"],
                 ["Fit · reuse first", "校准 · 沿用在前"], ["Fit · rescan first", "校准 · 复测在前"],
                 ["Fit · mean", "校准 · 双序均值"]],
        rows=[[NAMES[a], *[f'{m["successes"]} / {m["inspections"]}'
                           for suffix in ("normal", "reverse", "normal_fit", "reverse_fit", "mean_fit")
                           for m in [methods[f"{a}_{suffix}"]]]] for a in ARMS],
        caption=["These policies replay the same measured votes. A single order would need one forward and the mean would need two if run online.",
                 "这些策略回放同一批实测投票。若在线运行，单序需要一次前向，双序均值需要两次。"]))
    table.append(dict(
        title=["How do the physical outcomes compare?", "与固定动作和简单规则相比，物理结局如何？"],
        note=[f"Offline replay of fresh votes on {2*n} MuJoCo branches. Rescues and extra checks are relative to reusing the target at tick 72.",
              f"新采集的投票离线匹配 {2*n} 条 MuJoCo 分支。挽回和多余复测均以第 72 帧沿用旧目标为参照。"],
        columns=[["Rule", "规则"], ["Success", "成功"], ["Rescan now", "立即复测"], ["Rescued", "挽回"],
                 ["Lost", "误伤"], ["Checks on successes", "本可成功仍复测"], "U"],
        rows=[[label, f'{m["successes"]}/{n}', m["inspections"], m["rescues"], m["harms"],
               m["checks_on_success"], f'{m["mean_u"]:.5f}'] for k, label in METHODS.items() for m in [methods[k]]],
        caption=[f'Fitted sensor thresholds use the same development utility. Drift {fit["visual"]["threshold"]:.3f} mm, JEPA {fit["jepa"]["threshold"]:.3f}×. U excludes GPU wait.',
                 f'传感器阈值用同一开发集效用拟合。位移 {fit["visual"]["threshold"]:.3f} mm，JEPA {fit["jepa"]["threshold"]:.3f} 倍。效用 U 未计 GPU 等待。']))
    table.append(dict(
        title=["What changes at new forces?", "换推力会怎样？"],
        note=["Each cell shows successes followed by immediate checks. The 0.4, 0.55 and 1.35 N pulses were absent from calibration.",
              "每格依次为成功次数与立即复测次数。校准时没用过 0.4、0.55、1.35 N 的推力。"],
        columns=[["Force (N)", "推力 (N)"], *[METHODS[k] for k in ("reuse", "visual", "jepa",
                                                                 "uncapped_mean_fit", "surface_mean_fit")]],
        rows=[[f, *[f'{m[k]["successes"]} / {m[k]["inspections"]}'
                    for k in ("reuse", "visual", "jepa", "uncapped_mean_fit", "surface_mean_fit")]]
              for f in FORCES for m in [summary["by_force"][str(f)]["methods"]]],
        caption=[f"All rows share the same {layouts} unseen layouts. The strongest pulse exceeds the 1.06 N maximum in development.",
                 f"各行共用相同的 {layouts} 个新布局。最强推力超过开发面板的 1.06 N 上限。"]))
    table.append(dict(
        title=["What did the GPU measure?", "GPU 实际做了多少次推理？"],
        note=[f'{resources["uses"]} uses shared {pairs} distinct two-order requests on {resources["worker"]["device"]}. One prompt per forward, BF16.',
              f'{resources["uses"]} 次使用共用 {pairs} 个不同的双序请求。在 {resources["worker"]["device"]} 上以 BF16 串行前向。'],
        columns=[["Forwards", "实测前向"], ["Reused", "复用"], ["Median ms", "中位毫秒"],
                 ["p95 ms", "p95 毫秒"], ["> 40 ms", "超过 40 毫秒"], ["Peak MiB", "分配峰值 MiB"],
                 ["Reserved MiB", "保留峰值 MiB"]],
        rows=[[resources["measured_forwards"], resources["reused"], round(timing["median_ms"], 1),
               round(timing["p95_ms"], 1), f'{timing["over_40ms"]}/{pairs}', resources["peak_mib"],
               resources["peak_reserved_mib"]]],
        caption=["Times count prompt preparation and synchronized inference for a pair. They exclude loading, two warmups and transport. The 40 ms tick is a reference for this offline comparison.",
                 "双序计时包含提示处理与同步推理，不含加载、两次预热和传输。40 毫秒的控制周期仅供离线比较参考。"]))
    return dict(title=["Fast-RUA · Calibration", "Fast-RUA 阈值校准"], cards=table)
