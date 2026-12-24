"""Compare policies on recorded branches. Run from the project root."""

import argparse
import json
from dataclasses import asdict

from .evaluation import HZ, IDS, run, start_group, summarize
from .my_policy import choose
from .policy import Ballot, combine

DISPLAY = ("mine", "mixed", "jepa", "no_jepa", "mask", "geometry")

def inspect_case(key, obs, choices, paths):
    return {
        "case": key, "start_group": start_group(key), "hz": HZ,
        "observations": asdict(obs), "recorded_branches": paths,
        "choices": choices, "mixed_reason": combine(obs, mode="mixed")[1],
    }

def print_case(record, zh):
    data = record["observations"]
    actions = record["choices"]
    print(record["case"], "|", "起点分组" if zh else "Start group", record["start_group"])
    comparison = ">" if data["ratio"] > 1 else "<="
    print("JEPA 误差比" if zh else "JEPA ratio", data["ratio"], comparison, "1 ->", actions["jepa"])
    if data["robot"] == "g1":
        print("夹爪间距 mm" if zh else "Jaw opening (mm)", data["gap_mm"],
              "|", "杯子偏移 mm" if zh else "Cup offset (mm)", data["offset_mm"])
    print("\nFast-RUA 当时给各个动作的分数。分数越高，它越倾向选这个动作。" if zh else
          "\nRecorded Fast-RUA scores. Higher scores mean the model preferred that action.")
    for field, label in [("with_jepa", "+ JEPA"), ("without_jepa", "- JEPA")]:
        for vote in data[field]:
            ballot = Ballot(**vote)
            cells = "  ".join(f"{a} {s:.4f}" for a, s in zip(ballot.order, ballot.scores))
            print(f"  {label}   {cells}  -> {ballot.choice}")
    print("\n每个动作在仿真中的结果，以及这次选择它的策略" if zh else
          "\nRecorded result for each action and the policies that chose it this time")
    for action, outcome in record["recorded_branches"].items():
        label = ("成功" if zh else "ok  ") if outcome["ok"] else ("失败" if zh else "miss")
        names = [k for k in DISPLAY if actions.get(k) == action]
        print(f"  {action:8} {label}  {outcome['end_frame'] / HZ:5.2f} s   {', '.join(names) or '-'}")
    reasons = {
        "quiet": ("The ratio was at most 1, so the controller skipped both votes.", "误差比不超过 1，控制器没用到这两票。"),
        "agreed": ("Fast-RUA chose the same action in both orders.", "调换选项顺序后，Fast-RUA 仍选了同一个动作。"),
        "fallback": ("The votes differed, so the JEPA threshold decided.", "两次答案不同，控制器按 JEPA 阈值做决定。"),
        "disagree": ("The votes differed, so the controller checked the grip.", "两次答案不同，控制器根据夹爪和杯子的位置做决定。"),
        "veto": ("Both votes agreed, but the grip check ruled out that action.", "两票一致，但夹爪和杯子的位置不允许这样做。"),
    }
    print("mixed ->", actions["mixed"], "|", reasons[record["mixed_reason"]][int(zh)])

def print_summary(report, zh):
    n, branches = report["decisions"], report["recorded_branches"]
    if zh:
        print(f"本次用 {n} 个场景重新选动作，并从 {branches} 条仿真记录中查结果。")
        print("先看 mine（你的策略）。每行都和 mixed 比较。\n"
              "mixed 结合 JEPA 和 Fast-RUA，G1 还会检查夹爪和杯子的位置。")
        print("  策略      成功     改选  挽回    误伤  均成功  省时(秒)")
    else:
        print(f"Each policy made {n} decisions. We looked up the results in {branches} recorded branches.")
        print("Start with mine, your policy. Each row is compared with mixed.")
        print("The mixed policy uses JEPA and Fast-RUA. G1 also checks the jaw opening and cup position.")
        print("  Policy      OK  Changed  Wins  Losses    Both   Saved s")
    labels = {"normal": ("Panda stationary", "Panda 原位"),
              "shift": ("Panda shifted", "Panda 移杯"),
              "g1": ("G1 grip", "G1 夹杯")}
    for group, rows in report["groups"].items():
        print("\n" + labels[group][int(zh)])
        for k in DISPLAY:
            if k not in rows:
                continue
            r = rows[k]
            ok = f"{r['successes']}/{r['n']}"
            dt = r["mean_saved_s"]
            saved = f"{dt:+.3f}" if dt is not None else "-"
            print(f"  {k:9}{ok:>5}{len(r['changed']):9}{len(r['wins']):6}"
                  f"{len(r['losses']):8}{r['both']:8}{saved:>10}")
    if zh:
        print("\n挽回表示这一行成功而 mixed 失败。误伤则相反。\n"
              "省时只算两种方法都成功的局。正数表示这一行更快。")
        print("Panda 两组用的是同样 24 个起点。G1 有 12 个起点，每个起点试 5 种情况。")
        print("看一次模型选错的例子  python -m first_lab --lang zh --case shift-447")
        print("改好 first_lab/my_policy.py 里的 choose(obs) 后再跑一次，看看 mine 变了多少。")
    else:
        print("\nA win means this row succeeded where mixed failed. A loss means the opposite.\n"
              "Saved s averages the time for mixed minus this row's time when both succeeded.")
        print("Both Panda groups use the same 24 starts. G1 tests five conditions at each of 12 starts.")
        print("See a wrong vote with python -m first_lab --case shift-447")
        print("Edit choose(obs) in first_lab/my_policy.py, run again and compare the mine row.")

def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m first_lab", description=__doc__)
    parser.add_argument("--lang", choices=("en", "zh"), default="en", help="Choose the report language")
    parser.add_argument("--case", help="Inspect one decision, e.g. shift-447 or g1-6")
    parser.add_argument("--json", action="store_true", help="Print JSON with stable English keys")
    args = parser.parse_args(argv)
    zh = args.lang == "zh"
    if args.case is not None and args.case not in IDS:
        parser.error("未知回合。试试 shift-447 或 g1-6。" if zh else "Unknown case. Try shift-447 or g1-6.")
    try:
        records, decisions, outcomes = run(choose, args.case)
    except ValueError as exc:
        parser.error(str(exc))
    if args.case:
        k = args.case
        report = inspect_case(k, records[k], decisions[k], outcomes[k])
    else:
        report = {"reference": "mixed", "hz": HZ, "decisions": len(records),
                  "recorded_branches": sum(map(len, outcomes.values())),
                  "groups": summarize(decisions, outcomes),
                  "start_groups": {k: start_group(k) for k in IDS}}
    if args.json:
        print(json.dumps(report, indent=2, allow_nan=False))
        return
    print("EasyEmbodied Lab  |  " + ("作者 ZZH" if zh else "Author ZZH") + "  |", "离线分析仿真实录" if zh else "Offline analysis of simulation records")
    if args.case:
        print_case(report, zh)
    else:
        print_summary(report, zh)

if __name__ == "__main__":
    main()
