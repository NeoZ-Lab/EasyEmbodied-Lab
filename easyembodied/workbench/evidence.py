"""Build bilingual teaching tables from frozen simulation results, never from the demo."""
from __future__ import annotations

import argparse
from pathlib import Path

from ..records import digest
from .lessons import LABS, inspect_cards
from ..config import read_config as read, require
from ..intervention.study import file_hash, write

METHOD = ("Method", "方法")
N = ("Success", "成功")
SCANS = ("Rescans", "复测")
CALLS = ("Calls", "调用")
LATE = ("Late", "超时")
VALUE = ("Net U", "净效用")
CI = ("95% interval", "95% 区间")


def fmt(x, digits=5):
    return "—" if x is None else f"{x:.{digits}f}"


def interval(result):
    return " … ".join(fmt(x) for x in result["ci95"])


def success(m):
    return f'{m["successes"]}/{m["n"]}'


def card(title, note, columns, rows, caption):
    require(columns and rows and all(len(row) == len(columns) for row in rows), "Incomplete table")
    return dict(title=title, note=note, columns=columns, rows=rows, caption=caption)


def keys(r, g):
    names = {"expert": ("Expert", "限时补弹专家"), "score_rule": ("Sheet rule", "按谱按键"),
             "mlp": "MLP", "gru": "GRU", "score_gru": ("Score GRU", "只读谱 GRU"),
             "muted_gru": ("GRU · feedback masked", "GRU · 反馈屏蔽"),
             "chunk": "LeRobot ACT", "dagger": "MLP + DAgger"}
    by = r["groups"]
    size = (r["families"], r["cases"], r["episodes"])
    scores = []
    effects = []
    for k, name in names.items():
        primary = by["primary"][k]
        scores.append([name, *(fmt(by[s][k]["f1"]) for s in ("primary", "transfer", "tempo", "drop")),
                       f'{primary["successes"]}/{primary["trials"]}', fmt(r["latency_ms"][k]["p95"], 3)])
    for panel, name in (("primary", ("Training tempos", "训练节距")),
                        ("transfer", ("Later block", "移到第九音")),
                        ("tempo", ("New tempos", "新节距")), ("drop", ("Lost command", "丢指令"))):
        for k, base in (("gru", "score_rule"), ("dagger", "mlp")):
            d = by[panel][k]["delta"][base]
            effects.append([name, "GRU − rule" if k == "gru" else "DAgger − MLP", fmt(d["f1"]), interval(d)])
    return dict(title=("Piano", "钢琴"), cards=[
        card(("Did the intended notes sound?", "按下的音符真的响了吗？"),
             (f"{size[0]} held-out scores × 22 conditions. {size[1]} starts and {size[2]:,} episodes. Each F1 uses physical onsets.",
              f"留出 {size[0]} 首曲子，每首 22 种条件，共 {size[1]} 个配对初态、{size[2]:,} 次演奏。F1 依据真实琴键起音计算。"),
             [METHOD, ("Main F1", "主测试 F1"), ("Later block", "换阻塞位"), ("New tempo", "换节距"),
              ("Lost command", "丢指令"), ("Main passes", "主测试通过"), ("p95 ms", "p95 毫秒")], scores,
             ("Main tempos are 240 and 400 ms per note. The transfer block moves to note nine. New tempos are 320 and 480 ms. Learned results pool three fit seeds. ACT timing excludes queued actions.",
              "主测试节距为 240、400 毫秒。位置迁移将阻塞改到第九音，节距迁移改用 320、480 毫秒。学习策略汇总三个训练种子。ACT 推理耗时不含队列取值。")),
        card(("Which changes carried over?", "哪些改进能迁移？"),
             ("Paired differences in note F1. DAgger adds expert labels on states visited by the MLP.",
              "按起音 F1 配对求差。DAgger 用专家重新标注 MLP 亲自到达的状态。"),
             [("Condition", "条件"), ("Comparison", "对比"), "ΔF1", CI], effects,
             ("Intervals resample entire scores. Different training seeds do not create new songs.",
              "区间按整首乐曲重采样。多个训练种子不会增加曲目数。")),
        card(("Release a repeated key one tick early?", "重复音要提前一帧松手吗？"),
             ("An exploratory rule changes a GRU command only on the final tick before a repeated note.",
              "探索性规则仅在紧接着演奏相同琴键前的最后一帧改动 GRU 的按键请求。"),
             [("Pairs", "配对"), "GRU", ("With rule", "加规则"), ("Better", "改善"),
              ("Worse", "退步"), "ΔF1", CI],
             [[g["pairs"], fmt(g["gru"]), fmt(g["guard"]), g["improved"], g["harmed"],
               fmt(g["delta"]), interval(g)]],
             ("New tempos only. Use Repeated note and Second phrase in the piano demo to inspect two validation examples.",
              "这里只评估新节距。回到钢琴页点「重复音」再点「另一乐句」，可以查看两个来自验证集的片段。"))])


def arms(r, extra=None):
    labels = {"reuse": ("Reuse", "沿用旧杯位"), "inspect": ("Rescan", "复测杯位"),
              "visual": ("Drift > 8 mm", "位移 > 8 mm"), "threshold": "JEPA > 1×",
              "cut_jepa": f'JEPA > {r["cuts"]["jepa"]:.3f}×',
              "depth": ("Drift value", "位移价值"), "pair": ("Drift + JEPA", "位移 + JEPA"),
              "surface": ("Depth features", "深度特征"), "joint": ("Depth + JEPA", "深度 + JEPA")}
    cards = []
    for key, title in (("common", ("Forces seen in training", "训练见过的推力")),
                       ("novel", ("New forces at the same station", "同一工位的新推力"))):
        m = r[key]["methods"]
        c = r[key]["contrasts"]["joint-surface"]
        cards.append(card(title,
            ("One grasp boundary, two complete physical continuations. Higher utility favors a timely, successful grasp with fewer checks.",
             "同一个抓杯决定点展开两条完整物理轨迹。成功、用时较短、复测较少的决策效用更高。"),
            [METHOD, N, SCANS, ("Rescued", "挽回"), ("Checks on successes", "原本会成功仍复测"), "U"],
            [[name, success(m[k]), m[k]["inspections"], m[k]["rescues"], m[k]["checks_on_success"],
              fmt(m[k]["mean_u"])] for k, name in labels.items()],
            (f'Depth + JEPA minus depth alone. ΔU {fmt(c["gain"])} with a paired 95% interval of {interval(c)}. The two panels reuse the same held-out layouts.',
             f'深度加 JEPA 减去单用深度的效用差为 {fmt(c["gain"])}，配对 95% 区间为 {interval(c)}。两组推力使用相同的留出布局。')))
    if extra:
        m = extra["positive"]["methods"]
        d = extra["positive"]["contrasts"]["varied/joint vs grid/joint"]["utility"]
        labels = {"grid/joint": ("Fixed grid", "固定推力"), "varied/joint": ("Randomized", "随机推力"),
                  "threshold": "JEPA > 1×"}
        cards.append(card(("Does a wider training grid help?", "扩大训练推力覆盖有用吗？"),
            ("Separate study with equal training counts and new layouts. This table excludes the no-pulse controls.",
             "独立补充实验使用相同训练样本量和新布局。此表单列有扰动的情况。"),
            [METHOD, N, SCANS, "U"], [[name, success(m[k]), m[k]["inspections"], fmt(m[k]["mean_u"])]
                                     for k, name in labels.items()],
            (f'Randomized minus fixed ΔU {fmt(d["gain"])}. Paired 95% interval {interval(d)}.',
             f'随机推力对固定推力的 ΔU 为 {fmt(d["gain"])}，配对 95% 区间为 {interval(d)}。')))
    return dict(title=("Grasp", "抓杯"), cards=cards)


def scheduling(r):
    names = {"never": ("Never", "不调用"), "always": ("Always", "每次调用"),
             "fixed": ("First of four", "四例取首例"), "margin": ("Small |ΔU|", "小决策差值"),
             "adaptive": ("AMMA · gain", "AMMA · 预期收益")}
    cards = []
    for prefix, title in (("surface_", ("Depth features → add JEPA", "深度特征 → 按需加入 JEPA")),
                          ("depth_", ("Drift alone → add JEPA", "仅位移 → 按需加入 JEPA"))):
        m = r["all"]["methods"]
        d = r["all"]["contrasts"][prefix+"adaptive-"+prefix+"never"]
        s = r["order_replay"][prefix+"adaptive"]
        rows = []
        for key, label in names.items():
            v = m[prefix+key]
            rows.append([label, success(v), v["calls"], v["late"], v["inspections"], fmt(v["mean_u"]),
                         fmt(v["latency"]["p95_ms"], 3)])
        cards.append(card(title,
            ("A local predictor can request a fresh 19-error window. Each of the three budgeted methods can buy at most one window in each shuffled block of four.",
             "本地预测器可申请现场计算最近 19 个预测误差。三种限额方法各自在打乱顺序的每四例中最多调用一次。"),
            [METHOD, N, CALLS, LATE, SCANS, VALUE, ("p95 ms", "p95 毫秒")], rows,
            (f'AMMA vs never. {len(d["changed"])} action changes, ΔU {fmt(d["gain"])}, paired 95% interval {interval(d)}. Across 128 offline reorderings the call count ranged from {s["calls"][0]} to {s["calls"][1]}.',
             f'AMMA 相比不调用改变了 {len(d["changed"])} 次动作，ΔU 为 {fmt(d["gain"])}，配对 95% 区间为 {interval(d)}。另做 128 次离线重排，调用数为 {s["calls"][0]} 至 {s["calls"][1]}。')))
    return dict(title=("AMMA", "AMMA 调度"), cards=cards)

def consultation(r, rows):
    s = r["requests"]["always"]
    ds = r["methods"]
    labels = {"local": ("Local only", "仅本地"), "always": ("Always ask", "每次咨询"),
              "adaptive": ("AMMA · gain", "AMMA · 预期收益"), "blocking": ("Wait · diagnostic", "等待 · 诊断")}
    stats = [[name, success(ds[k]), ds[k]["calls"], "—" if k=="blocking" else ds[k]["late"],
              ds[k]["sources"].get("rua", 0), fmt(ds[k]["mean_u"])] for k, name in labels.items()]
    records = []
    for row in rows:
        e = row["early"]
        receipt = e["receipt"]
        res = receipt["response"]
        votes = [run["scores"]["inspect"] for run in res["runs"]]
        choices = row["decisions"]
        records.append(dict(layout=row["reset_seed"], force=row["force_n"],
            tick=e["tick"], deadline=e["deadline_ms"], sent=receipt["sent_ms"],
            received=receipt["received_ms"], locked=e["sealed_ms"], peak=e["request"]["evidence"]["peak"],
            views=e["request"]["evidence"]["views"], size=e["observation"]["size"],
            ages=e["observation"]["wrist_age"], verdict=receipt["verdict"], votes=votes,
            local=choices["local"]["action"], estimated=choices["local"]["cheap"]["delta"],
            executed=choices["always"]["action"], reason=choices["always"]["reason"],
            diagnostic=choices["blocking"]["action"], adaptive=choices["adaptive"]["reason"],
            adaptive_gain=choices["adaptive"]["gain"], delta=row["label"]["delta"],
            actual={a: p["ok"] for a, p in row["outcomes"].items()},
            input_sha256=res["digest"], model_sha256=res["model_sha256"]))
    require(len(records) == s["calls"] == ds["local"]["n"], "Missing advisory receipts")
    deadline = records[0]["deadline"]
    return dict(title=("Fast-RUA", "Fast-RUA"), records=records, cards=[
        card(("Can the advisor answer in time?", "模型能赶在机械臂下降前回答吗？"),
             (f'Both ballot orders had {deadline} ms. {s["timely"]}/{s["calls"]} full responses arrived on time. Each late or disputed call keeps the local action.',
              f'双序投票共用 {deadline} 毫秒。完整答复中 {s["timely"]}/{s["calls"]} 按时返回。超时或意见不一致时保留本地动作。'),
             [METHOD, N, CALLS, LATE, ("RUA decisions", "RUA 决策"), VALUE], stats,
             ("The last row reuses eventual replies and charges for additional waiting. It cannot change any live command.",
              "末行复用最终收到的答复，另计超出窗口的等待时间。诊断不会改写已下发的指令。")),
        card(("Where was time spent?", "耗时在哪里？"),
             (f'Serial, warmed local model. Peak allocated GPU memory {fmt(s["peak_mib"]/1024,2)} GiB. Times are in milliseconds.',
              f'使用预热的本地模型串行投票。进程峰值分配显存 {fmt(s["peak_mib"]/1024,2)} GiB。时间单位为毫秒。'),
             [("Timer", "计时范围"), "p50", "p95", ("Max", "最大值")],
             [[label, *(fmt(s[k][t], 2) for t in ("median_ms", "p95_ms", "max_ms"))]
              for k, label in (("inference", ("Model pair", "模型双序")), ("wall", ("Full call", "整次调用")),
                               ("sealed", ("Action locked", "动作锁定")))],
             ("Call and lock timers start when frame 60 is available. The next 12 simulated steps run at 25 Hz. GPU contention can affect this measurement.",
              "整次调用和锁定动作从第 60 帧观测就绪起计时，随后 12 帧按 25 Hz 推进。共享 GPU 负载会影响结果。"))])


def matched(r):
    data = []
    for base, label in (("surface", ("Depth features", "深度特征")), ("depth", ("Drift", "位移"))):
        route = r["routes"][base]
        for k, ref in (("random_blocks", ("Random blocks", "随机选四例组")),
                       ("same_blocks", ("Same blocks", "固定四例组"))):
            o = route[k]
            low, high = o["sampled_gap"]["central95"]
            data.append([label, ref, o["calls"], fmt(o["mean_u"], 6),
                         fmt(o["adaptive_minus_expected"]["mean_u"], 6),
                         f"{fmt(low,6)} … {fmt(high,6)}"])
    return card(("What if we spent the same calls at random?", "同样的次数，随机调用会怎样？"),
                ("Post-hoc allocation replay with the measured call costs, late responses and outcomes.",
                 "按记录的调用代价、超时与物理结果，事后重新分配调用机会。"),
                [("Input", "输入"), ("Reference", "分配方式"), CALLS, ("Expected U", "期望 U"),
                 ("AMMA − expected", "AMMA − 期望"), ("Central 95% of gaps", "差值中间 95%")], data,
                (f'{r["sampling"]["draws"]:,} random schedules on the fixed stream. The range describes allocation variability only. No additional physical trials.',
                 f'在固定次序下重放 {r["sampling"]["draws"]:,} 次。范围只表示调用位置随机性，没有增加独立物理样本。'))


def planning(cfg, plan, test, live):
    ids = [cfg["baseline"], *cfg["candidates"]]
    best = plan["winner"]
    rows = []
    for k in ids:
        rich, limited = [plan["tables"][b][k] for b in ("surface", "depth")]
        valid = rich["valid"] and limited["valid"]
        rows.append([k + (" ★" if k == best else ""),
                     fmt(plan["selection_u"][k], 7) if valid else ("Fallback", "已回退"),
                     *["".join(tab["table"]) if tab["valid"] else "—" for tab in (rich, limited)],
                     rich["splits"] + limited["splits"] if valid else "—"])
    cards = [card(("Which Qwen plan survived validation?", "哪个 Qwen 计划通过了验证？"),
                  ("The planners saw aggregate gains from 432 development cases. ★ marks the highest-scoring eligible Qwen on 216 other development cases. The prompt specified the calculation.",
                   "规划模型只看到 432 个开发案例的汇总收益。★ 表示在另 216 例上效用最高的合格 Qwen。提示中已给出计算方法。"),
                  [("Endpoint", "模型"), ("Dev U", "开发 U"), ("Depth plan", "深度计划"),
                   ("Drift plan", "位移计划"), ("Order splits", "异序分歧")], rows,
                  ("L keeps the local choice. J buys State-JEPA for the value head. T buys it for the calibrated threshold. A disagreement defaults to L. A dash marks rejected plans. The selection only covers this task and gateway.",
                   "L 采用本地动作，J 调用 State-JEPA 后使用价值头，T 改用标定阈值。异序分歧时保留 L，横线表示无效。此排名仅适用于当前任务和网关。"))]
    for base, title in (("surface", ("Full depth features", "完整深度特征")),
                        ("depth", ("Displacement only", "仅位移"))):
        key = lambda x: base + "/" + x
        d = test[base]["contrasts"][key(best)+"-"+key("local")]
        rows = []
        for k, name in [("local", ("Local", "本地")), ("always", ("Always", "每次调用")),
                        ("empirical", ("Empirical table", "统计表")), *((v, v) for v in ids)]:
            m = test[base]["methods"][key(k)]
            valid = k in ("local", "always") or plan["tables"][base][k]["valid"]
            if not valid:
                name = (k + " · fallback", k + " · 回退")
            rows.append([name, success(m), m["calls"], m["inspections"], fmt(m["operating_u"], 6),
                         fmt(m["amortized"], 6), fmt(m["mean_u"], 6)])
        cards.append(card(title,
            ("64 new layouts × 13 pushes. Each gated method gets at most one JEPA call per shuffled block of four. Preparation includes two requests per table and measured waiting.",
             "64 个新布局，各 13 档推力。每种调度方法在打乱的每四例中至多调用一次 JEPA。制表成本含两次请求与实际等待。"),
            [METHOD, N, ("JEPA calls", "JEPA 次数"), SCANS, ("Run U", "运行 U"),
             ("Prep / case", "每例制表成本"), VALUE], rows,
            (f'{best} minus local, including preparation. ΔU {fmt(d["gain"],6)}. Paired layout interval {interval(d)}. A fallback row measures local decisions with the failed plan cost.',
             f'{best} 相比本地的净 ΔU 为 {fmt(d["gain"],6)}，按布局配对的区间为 {interval(d)}。回退行衡量本地行为并计入规划失败的成本。')))
    rows = []
    for name, r in live["response"].items():
        timer = r["timing"]
        rows.append([name, f'{r["valid"]}/{timer["n"]}', r["accepted"], fmt(timer["median_ms"], 1),
                     fmt(timer["p95_ms"], 1), success(live["methods"][name])])
    cards.append(card(("What if we call the model during motion?", "如果在运动中直接询问模型？"),
        ("Eight new starts per model. At tick 60 each endpoint received the same numeric cues. The arm locked its action at tick 72.",
         "两种模型各用 8 个相同的新初态。在第 60 帧接收相同数值观测，机械臂在第 72 帧锁定动作。"),
        [("Endpoint", "模型"), ("Valid", "有效返回"), ("Used ≤480 ms", "480 毫秒内采纳"),
         ("p50 ms", "中位毫秒"), ("p95 ms", "p95 毫秒"), N], rows,
        ("A late answer cannot change the command. The live workbench can use the saved plans above without any API access.",
         "迟到答复无法改写动作。抓杯工作台可以读取上方已存的调度计划并重新仿真，全程无需 API。")))
    return dict(title=("Qwen & DeepSeek", "Qwen 与 DeepSeek"), cards=cards)


def add_planning(root, load, files):
    folder = "amma/planning"
    cfg = load(folder, "spec.json")
    plan = load(folder, "frozen.json")
    require(digest({k: v for k, v in plan.items() if k != "sha256"}) == plan["sha256"]
            and digest(cfg) == plan["spec"], "Planner or configuration changed")
    reports = []
    for part in ("transfer", "live"):
        path = folder + "/" + part
        hashes = load(path, "hashes.json")
        record = load(path, "manifest.json")
        reports.append(load(path))
        require(record["frozen"] == plan["sha256"] and files[path+"/summary.json"] == hashes["summary"]
                and file_hash(root / path / "evaluation.jsonl") == hashes["evaluation"],
                "Changed planning evidence")
    result = planning(cfg, plan, *reports)
    if (root / "amma/sensitivity/summary.json").is_file():
        study = load("amma/sensitivity")
        require(study["frozen"] == plan["sha256"] and study["frozen_winner"] == plan["winner"]
                and study["transfer_hashes"] == load(folder + "/transfer", "hashes.json"),
                "Order replay does not match the selected planner")
        result["cards"].append(order_effects(study, cfg["candidates"]))
    return result


def order_effects(study, candidates):
    trials = study["sampling"]["draws"]
    winner = study["frozen_winner"]
    deltas = study["transfer"]["depth/" + winner]["shuffled"]["delta_net"]
    options = [name for name in candidates if name in study["development"]["0"]["original"]]
    rows = []
    for n, data in study["development"].items():
        wins = data["wins"]
        require(set(wins) <= set(options) and sum(wins.values()) == trials, "Inconsistent planner rankings")
        rows.append([int(n) if int(n) else ("Excluded", "不计"), data["winner"], *(wins.get(k, 0) for k in options)])
    return card(("Does the preferred Qwen depend on order?", "调度顺序会改变 Qwen 的排名吗？"),
        (f'Wins on {trials:,} reshuffles of the same {study["development_n"]} validation cases. Rows vary how many uses share the cost of preparing a plan. The original selection excludes that fee.',
         f'对同一批 {study["development_n"]} 个验证案例重排 {trials:,} 次，比较每个合格模型获胜的次数。各行改变分摊制表成本的使用次数。原定选型不计制表费。'),
        [("Uses per plan", "分摊次数"), ("Original order", "原顺序第一名"), *options], rows,
        (f'Separate transfer replay for {winner}, displacement only. Net ΔU vs local ranged from {fmt(deltas["min"],6)} to {fmt(deltas["max"],6)}. These are order effects on recorded outcomes. No models were rerun or reselected.',
         f'迁移集另行重排，仅给位移时，{winner} 相对本地的净 ΔU 范围为 {fmt(deltas["min"],6)} 至 {fmt(deltas["max"],6)}。这里重复使用已有结果，没有重新推理或重新选型。'))


def independent(root, select=()):
    """A single study can be exported without reading any other run or importing a scheduler."""
    files, groups = {}, {}
    for key, folder, page, _ in LABS:
        if select and key not in select:
            continue
        path = root / folder / "card.json"
        if path.is_file():
            groups[key] = inspect_cards(read(path))
            files[folder + "/card.json"] = file_hash(path)
            if page and (path.parent / page).is_file():
                files[folder + "/" + page] = file_hash(path.parent / page)
    require(not set(select).difference(groups), "Missing requested study cards")
    return dict(author="ZZH", groups=groups, sources=files)


def build(root, *, matched_path=None):
    files = {}

    def load(name, filename="summary.json"):
        p = root / name / filename
        files[name + "/" + filename] = file_hash(p)
        return read(p)

    groups = {}
    if (root / "piano/test-report/summary.json").is_file():
        main = load("piano/test-report")
        guard = load("piano/guard-test")
        require(main["split"] == load("piano/guard-test", "frozen.json")["split"] == "test"
                and main["matched_validation"] and main["matched_expert"] == 144
                and main["csv"] == file_hash(root / "piano/test-report/episodes.csv"),
                "Expected independent G1 results and validated trajectories")
        groups["piano"] = keys(main, guard)
    if (root / "panda/v1/summary.json").is_file():
        arm = load("panda/v1")
        require(arm["test"] == file_hash(root / "panda/v1/test.jsonl"), "Changed Panda cases")
        varied = load("panda/coverage") if (root / "panda/coverage/summary.json").is_file() else None
        groups["panda"] = arms(arm, varied)
    for name, key in (("cpu", "amma"), ("rua", "rua")):
        folder = "amma/" + name
        if not (root / folder / "hashes.json").is_file():
            continue
        hashes = load(folder, "hashes.json")
        summary = load(folder)
        require(files[folder + "/summary.json"] == hashes["summary.json"]
                and hashes["evaluation.jsonl"] == file_hash(root / folder / "evaluation.jsonl"),
                "Changed scheduling evidence")
        if name == "cpu":
            groups[key] = scheduling(summary)
        else:
            from ..amma.study import read_rows
            groups[key] = consultation(summary, read_rows(root / folder / "evaluation.jsonl"))
    if matched_path:
        replay = read(matched_path)
        require("amma" in groups and replay["study"] == load("amma/cpu", "hashes.json"),
                "Random allocation replay is for another stream")
        files["matched/summary.json"] = file_hash(matched_path)
        groups["amma"]["cards"].append(matched(replay))
    if (root / "amma/planning/live/hashes.json").is_file():
        groups["planner"] = add_planning(root, load, files)
    labs = independent(root)
    groups.update(labs["groups"])
    files.update(labs["sources"])
    require(groups, "No measured test studies found")
    return dict(author="ZZH", groups=groups, sources=files)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True, help="Root containing the completed study directories")
    parser.add_argument("--out", type=Path, required=True, help="New study JSON file")
    parser.add_argument("--matched", type=Path, help="Optional matched allocation summary")
    parser.add_argument("--lessons", action="store_true", help="Copy trusted, standalone lesson HTML beside the JSON")
    parser.add_argument("--only", nargs="+", choices=[key for key, *_ in LABS],
                        help="Export these independent studies without any scheduler or training reports")
    args = parser.parse_args(argv)
    if args.only and args.matched:
        parser.error("--matched applies only to the complete scheduling study")
    data = independent(args.root, args.only) if args.only else build(args.root, matched_path=args.matched)
    args.out.parent.mkdir(exist_ok=True, parents=True)
    if args.lessons:
        for key, folder, page, name in LABS:
            if page and folder + "/" + page in data["sources"]:
                path = args.out.parent / name
                if path.exists():
                    require(file_hash(path) == data["sources"][folder + "/" + page], "Lesson already exists and differs")
                    continue
                with path.open("xb") as f:
                    f.write((args.root / folder / page).read_bytes())
    write(args.out, data)
    print("Included", ", ".join(data["groups"]))


if __name__ == "__main__":
    main()
