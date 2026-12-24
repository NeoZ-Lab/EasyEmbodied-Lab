"""Bilingual workbench tables. They depend only on the public aggregate schema."""

NAMES = {
    "video": ["V-JEPA · early", "V-JEPA · 提前预测"],
    "pixels": ["RGB pixels", "RGB 像素"],
    "motion": ["RGB change", "RGB 变化幅度"],
    "depth": ["Depth displacement", "深度位移"],
    "prior": ["Training failure rate", "训练集失败率"],
    "last": ["V-JEPA · last × 4", "V-JEPA · 末帧重复四次"],
    "reversed": ["V-JEPA · reversed", "V-JEPA · 倒序输入"],
    "late": ["V-JEPA · until fork", "V-JEPA · 看到分叉时刻"],
    "reuse": ["Always reuse", "始终沿用"],
    "inspect": ["Always rescan", "始终复测"],
}


def _contrast(estimate):
    a, b = estimate["ci95"]
    return f'{estimate["delta"]:+.4f} [{a:+.4f}, {b:+.4f}]'


def card(summary):
    total = summary["all"]
    n, families = total["n"], total["layouts"]
    methods, delta = total["methods"], _contrast(summary["primary"])
    timing = summary["runtime"]
    first, second, third = [], [], []
    for key in ("video", "pixels", "motion", "depth", "prior", "reuse", "inspect"):
        m = methods[key]
        first.append([NAMES[key], f'{m["brier"]:.4f}' if "brier" in m else "—",
                      f'{m["success"]}/{n}', m["inspect"], m["rescue"], m["harm"]])
    for key in ("video", "last", "reversed", "late"):
        m = methods[key]
        change = total["contrasts"].get("video-" + key, {}).get("changed", 0)
        second.append([NAMES[key], f'{m["brier"]:.4f}', f'{m["correct"]}/{n}', change,
                       f'{m["success"]}/{n}'])
    for force, panel in summary["by_force"].items():
        group = panel["methods"]
        third.append([force, panel["n"], group["reuse"]["success"], group["inspect"]["success"],
                      group["pixels"]["success"], group["video"]["success"], group["video"]["inspect"]])
    p95 = timing["p95_ms"]
    novel = summary["novel"]
    return dict(title=["V-JEPA", "V-JEPA"], cards=[
        dict(title=["Can four frames predict a missed task?", "四帧画面能预判任务失败吗？"],
             note=[f"{families} held-out Panda layouts, {n} paired trials. Predict failure if the robot keeps the old cup measurement. Rescan at scores of 0.5 or more.",
                   f"Panda 仿真留出 {families} 个新布局，共 {n} 个配对场景。模型提前 480 毫秒预测沿用旧杯位是否会导致任务失败，分数达到 0.5 就复测。"],
             columns=[["Method", "方法"], "Brier ↓", ["Task success", "任务成功"], ["Rescans", "复测"],
                      ["Rescued", "挽回"], ["Harmed", "退步"]], rows=first,
             caption=[f"Lower Brier means lower squared prediction error. V-JEPA minus pixels {delta}, with a 95% interval resampling layouts. Success uses the measured branch.",
                      f"Brier 是预测均方误差，越低越好。V-JEPA 减像素为 {delta}，括号内为按布局重采样的 95% 区间。成功数来自实测分支。"]),
        dict(title=["How much does timing matter?", "输入时序影响多大？"],
             note=["The early window ends 480 ms before the decision. Reverse it with the same probe, or refit using the last frame alone or a later window.",
                   "提前预测只用第 51、54、57、60 帧。倒序输入沿用同一探针。末帧重复和看到第 72 帧的两组分别重训探针。"],
             columns=[["View", "画面"], "Brier ↓", ["Correct forecasts", "预测正确"],
                      ["Actions changed vs early", "相比提前预测改动动作"], ["Task success", "任务成功"]],
             rows=second,
             caption=[f"Frozen ViT-g/384 on {timing['gpu']}. Warm single-clip p95 {p95:.1f} ms over {timing['warm_n']} calls. Offline comparison without enforcing a robot deadline.",
                      f"冻结 ViT-g/384，在 {timing['gpu']} 上预热后单片段测 {timing['warm_n']} 次，p95 为 {p95:.1f} 毫秒。离线评估未执行实时截止限制。"]),
        dict(title=["Which tray forces were difficult?", "哪些推力下更容易失败？"],
             note=["Each row reuses the same test layouts. Task success includes placing the cup and closing the door. Only 0 and 1.06 N appeared in training.",
                   "每行使用同一批留出布局。成功要求完成放杯、关门等整段任务。表内仅 0 和 1.06 牛在训练中出现。"],
             columns=[["Force (N)", "推力（牛）"], ["Cases", "场景"], ["Reuse wins", "沿用成功"],
                      ["Rescan wins", "复测成功"], ["Pixel wins", "像素成功"],
                      ["V-JEPA wins", "V-JEPA 成功"], ["V-JEPA rescans", "V-JEPA 复测"]],
             rows=third,
             caption=[f"Across {novel['n']} trials at six unseen forces, V-JEPA minus pixels in Brier was {_contrast(novel['contrasts']['video-pixels']['brier'])}. One simulated workcell.",
                      f"六种新推力共 {novel['n']} 例，V-JEPA 减像素的 Brier 差为 {_contrast(novel['contrasts']['video-pixels']['brier'])}。仅覆盖一个仿真工位。"])
    ])
