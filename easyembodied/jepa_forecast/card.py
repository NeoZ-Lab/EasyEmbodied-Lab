"""Bilingual workbench views of the sealed displacement forecasts."""
from __future__ import annotations


def _interval(value):
    return f"[{value[0]:.2f}, {value[1]:.2f}]"


def _point(x):
    return f"({x[0]:.1f}, {x[1]:.1f})"


def card(data):
    names = {
        "video": ["V-JEPA · four frames", "V-JEPA · 四帧"],
        "pixels": ["RGB pixels", "RGB 像素"],
        "last": ["V-JEPA · last ×4", "V-JEPA · 末帧 ×4"],
        "reversed": ["V-JEPA · reverse", "V-JEPA · 倒序"],
        "track": ["RGB tracker · learned", "颜色跟踪 · 学习"],
        "rgb_cv": ["RGB tracker · constant speed", "颜色跟踪 · 恒速"],
        "zero": ["No motion", "零位移"],
        "prior": ["Training mean", "训练均值"],
        "depth": ["Depth · learned", "深度 · 学习"],
        "depth_cv": ["Depth · constant speed", "深度 · 恒速"],
    }
    gains = data["primary"]
    score = data["all"]["methods"]
    header = ["Method", "方法"]
    rows = []
    for method, name in names.items():
        m = score[method]
        rows.append([name, f'{m["mean_mm"]:.2f}', _interval(m["ci95_mm"]),
                     f'{m["median_mm"]:.2f}', f'{m["p95_mm"]:.2f}'])
    endpoints = dict(
        title=["Where will the visible cup surface move in 480 ms?", "480 毫秒后，观测到的杯面会移动多少？"],
        note=["40 new Panda layouts × 8 tray forces. Predict the change in the measured XY centroid between "
              "ticks 60 and 72. Only ticks 51, 54, 57 and 60 are available at prediction. Lower error is better.",
              "40 个全新 Panda 布局，每个测试 8 档托盘推力。只用第 51、54、57、60 帧预测第 60 到 72 帧的可见杯面中心 XY 变化。误差越小越好。"],
        columns=[header, ["Mean mm", "平均误差 mm"], ["95% CI", "95% 区间"], ["Median", "中位数"], "p95"],
        rows=rows,
        caption=[f'V-JEPA minus pixels was {gains["delta"]:+.2f} mm, paired 95% interval '
                 f'{_interval(gains["ci95"])}. Resample layouts. The last two methods use an additional '
                 'segmented depth view. No grasp or policy benefit was tested.',
                 f'V-JEPA 减去像素基线的平均误差为 {gains["delta"]:+.2f} 毫米，按布局配对重采样的 95% 区间为 '
                 f'{_interval(gains["ci95"])}。末两行使用额外的分割深度视角。实验未评估抓取或策略收益。'])
    forces = dict(
        title=["At which forces did forecasts miss?", "哪些推力下预测偏差大？"],
        note=["Each row averages 40 layouts. Only 0 and 1.06 N were included in the training grid. "
              "The zero forecast's error equals the measured displacement length.",
              "每行对 40 个布局取平均。表内仅 0 和 1.06 牛在训练中出现。零位移预测的误差等于实际测得的位移长度。"],
        columns=[["Force N", "推力 N"], ["Motion mm", "位移 mm"], "V-JEPA", ["Pixels", "像素"],
                 ["RGB speed", "颜色恒速"], ["Depth speed", "深度恒速"]],
        rows=[[f, *(f'{row["methods"][key]["mean_mm"]:.2f}'
                    for key in ("zero", "video", "pixels", "rgb_cv", "depth_cv"))]
              for f, row in data["by_force"].items()],
        caption=["All values are mean Euclidean errors in mm. The RGB tracker uses the known cup liner colour. "
                 "Constant-speed extrapolation extends the motion from tick 51 to 60.",
                 "误差为二维欧氏距离的平均值，单位为毫米。RGB 跟踪器利用杯底的已知颜色。恒速法外推第 51 到 60 帧的运动。"])
    hard = dict(
        title=["Which forecasts missed by the most?", "哪些样本偏差最大？"],
        note=["Largest four-frame V-JEPA errors from four different layouts. Each vector gives Δx and Δy in mm.",
              "按四帧 V-JEPA 误差从大到小挑选 4 个不同布局。每个向量依次给出 Δx、Δy，单位为毫米。"],
        columns=[["Layout", "布局"], ["Force N", "推力 N"], ["Forecast", "预测位移"], ["Measured", "实测位移"],
                 ["Error mm", "误差 mm"], ["Pixel error", "像素误差"]],
        rows=[[r["seed"], r["force_N"], _point(r["video_mm"]), _point(r["target_mm"]),
               f'{r["error_mm"]:.2f}', f'{r["pixels_error_mm"]:.2f}'] for r in data["hardest"]],
        caption=["The target is a visible surface centroid from sparse depth rays. Visibility and sampling "
                 "can change it independently of rigid-body translation.",
                 "目标由稀疏深度射线命中杯面的可见点求均值。可见性和采样也会改变读数，因此它与杯子刚体平移可能不同。"])
    return dict(title=["V-JEPA · Forecast", "V-JEPA · 位移预测"], cards=[endpoints, forces, hard])
