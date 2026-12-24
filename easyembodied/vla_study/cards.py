"""Bilingual workbench tables derived exclusively from an audited full run. Author ZZH."""
from __future__ import annotations

from .protocol import check


def cards(summary):
    check(summary["scope"] == "native", "A short test cannot supply a study panel")
    starts = summary["distinct_starts"]
    k_order = ["5", "10", "25"]
    rows, tasks, pairs = [], [], []
    for k in k_order:
        c = summary["conditions"][k]
        rows.append([int(k), f'{c["replans_per_sim_second"]:g}', f'{c["successes"]}/{c["n"]}',
                     c["calls"], c["steps"], round(c["median_generate_ms"], 2), round(c["select_ms_per_control"], 2)])
    for t in summary["tasks"]:
        tasks.append([t["suite"].removeprefix("libero_").title(), t["horizon"],
                      *(f'{t["successes"][k]}/{t["n"]}' for k in k_order)])
    for k in ("5", "25"):
        pair = summary["vs_10"][k]
        pairs.append([f"{k} vs 10", len(pair["wins"]), len(pair["losses"]),
                      len(pair["both_succeeded"]), len(pair["both_failed"]), pair["changed"]])
    repeat = summary["repeat"]
    en = "matched" if repeat["same_trace"] else "differed"
    zh = "一致" if repeat["same_trace"] else "存在差异"
    return dict(title=["SmolVLA", "SmolVLA"], cards=[
        dict(title=["How often should the robot look again?", "机器人隔几步再看一次？"],
             note=[f'SmolVLA ran on CUDA for {starts} LIBERO starts. Each inference proposed 50 commands. '
                   'The controller used the first k before replanning at the next observation.',
                   f'SmolVLA 在 GPU 上完成了 {starts} 个 LIBERO 初态的配对实验。每次推理给出 50 条命令，'
                   '控制器执行前 k 条后根据新观测重新规划。'],
             columns=["k", ["Plan Hz", "重规划 Hz"], ["Success", "成功"], ["Inferences", "推理"],
                      ["Steps", "控制步"], ["ms/plan", "毫秒/次推理"], ["ms/step", "毫秒/步"]], rows=rows,
             caption=["At 20 Hz, nominal planning frequency is 20/k. Times show the median for fresh plans "
                      "and the synchronized select_action mean across all commands, including queue reads. "
                      "The simulator waits for the shared GPU.",
                      "仿真时钟为 20 Hz，名义重规划频率为 20/k。单次推理耗时取中位数。"
                      "每步耗时按同步计时的 select_action 总耗时除以控制步数，含队列取值。仿真会等待共享 GPU。"]),
        dict(title=["Where did the robot succeed?", "哪些任务做到了？"],
             note=["Task 0 from each suite, with fixed initial states 0, 1 and 2. "
                   "Every condition used the full native deadline.",
                   "每个套件取第 0 个任务，使用固定初态 0、1、2。三种条件都使用原生步数上限。"],
             columns=[["Suite", "套件"], ["Limit", "上限"], "k = 5", "k = 10", "k = 25"],
             rows=tasks,
             caption=["The four tasks are a small fixed sample. The results do not estimate success across LIBERO.",
                      "这里只选了四个固定任务，无法据此估计整个 LIBERO 的成功率。"]),
        dict(title=["Which starts changed outcome?", "同一起点下，结果如何变化？"],
             note=["The reference executes ten commands. A win means only the alternative succeeded. "
                   "Changed means a sent command differed on at least one aligned tick.",
                   "参照组每次执行十步。胜指只有对照中的另一种设置成功。动作改变指在共同时间段内，"
                   "至少一步发给模拟器的命令不同。"],
             columns=[["k", "执行步数"], ["Wins", "胜"], ["Losses", "负"], ["Both succeeded", "均成功"],
                      ["Both failed", "均失败"], ["Changed", "动作改变"]], rows=pairs,
             caption=[f'One extra k = 10 run {en} on the untimed trace. The repeat and 12-step warm-up '
                      f'are excluded from the {summary["main_rollouts"]} scored runs.',
                      f'额外复跑的一条 k = 10 轨迹去掉计时后与原记录{zh}。'
                      f'正式评测共 {summary["main_rollouts"]} 条，未计入复测和 12 步预热。'])])


def page(summary, rows, book):
    """Embed only displayed measurements. Never evaluate strings from the trace as code."""
    import json
    from .protocol import HERE

    check(summary["scope"] == "native", "A short test cannot supply a trace viewer")
    traces = {}
    for row in rows:
        spec = row["spec"]
        if spec["role"] != "main":
            continue
        steps = row["frames"][:-1]
        traces[spec["id"]] = dict(
            position=[[round(x * 1000, 4) for x in frame["state"][:3]] for frame in row["frames"]],
            command=[[round(x, 7) for x in frame["action"]] for frame in steps],
            ms=[round(frame["select_ms"], 3) for frame in steps],
            inferred=[frame["tick"] for frame in steps if "chunk" in frame])
    data = json.dumps(dict(summary=summary, traces=traces, cards=book["cards"]),
                      ensure_ascii=False, allow_nan=False, separators=(",", ":")).replace("<", r"\u003c")
    html = (HERE / "viewer.html").read_text(encoding="utf-8")
    for key, name in (("__CSS__", "viewer.css"), ("__JS__", "viewer.js")):
        html = html.replace(key, (HERE / name).read_text(encoding="utf-8"))
    return html.replace("__DATA__", data)


def paired_csv(summary):
    """One row per matched start. Kept separate from the repeat and warm-up."""
    import csv
    from io import StringIO

    check(summary["scope"] == "native", "A short test contains no paired starts")
    table = StringIO()
    writer = csv.writer(table, lineterminator="\n")
    columns = ["ok", "steps", "calls", "outside_unit_box", "select_ms"]
    writer.writerow(["case", "suite", "reset", "start_sha256",
                     *(f"{field}_k{k}" for k in ("5", "10", "25") for field in columns),
                     "first_different_tick_k5_vs_k10", "first_different_tick_k25_vs_k10"])
    for pair in summary["pairs"]:
        conditions = pair["conditions"]
        writer.writerow([pair["case"], pair["suite"], pair["reset"], conditions["10"]["start_sha256"],
                         *(conditions[k][field] for k in ("5", "10", "25") for field in columns),
                         *(pair["vs_10"][k]["first_different_tick"] for k in ("5", "25"))])
    return table.getvalue()
