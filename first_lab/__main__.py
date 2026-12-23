"""Compare policies on recorded branches. Run from the project root."""

import argparse
import json
from dataclasses import asdict

from .evaluation import HZ, IDS, run, summarize
from .my_policy import choose
from .policy import Ballot, combine

DISPLAY = ("mine", "mixed", "jepa", "no_jepa", "mask", "geometry")


def start_group(key):
    """Keep related starts together for any later grouped analysis."""
    family, index = key.split("-")
    return f"g1-start-{int(index) // 5}" if family == "g1" else f"panda-start-{index}"


def inspect_case(key, obs, choices, paths):
    return {
        "case": key, "start_group": start_group(key), "hz": HZ,
        "observations": asdict(obs), "recorded_branches": paths,
        "choices": choices, "mixed_reason": combine(obs, mode="mixed")[1],
    }


def print_case(record, zh):
    data = record["observations"]
    actions = record["choices"]
    print(record["case"], "|", "同组起点" if zh else "Start group", record["start_group"])
    comparison = ">" if data["ratio"] > 1 else "<="
    print("JEPA 误差比" if zh else "JEPA ratio", data["ratio"], comparison, "1 ->", actions["jepa"])
    if data["robot"] == "g1":
        print("指距 mm" if zh else "Gap mm", data["gap_mm"],
              "|", "偏移 mm" if zh else "Offset mm", data["offset_mm"])
    print("\nFast-RUA 实录分数，表示候选偏好" if zh else "\nRecorded Fast-RUA scores measure menu preference")
    for field, label in [("with_jepa", "+ JEPA"), ("without_jepa", "- JEPA")]:
        for vote in data[field]:
            ballot = Ballot(**vote)
            cells = "  ".join(f"{a} {s:.4f}" for a, s in zip(ballot.order, ballot.scores))
            print(f"  {label}   {cells}  -> {ballot.choice}")
    print("\n实录结局及本次选择" if zh else "\nRecorded outcomes and recomputed choices")
    for action, outcome in record["recorded_branches"].items():
        label = ("成功" if zh else "ok  ") if outcome["ok"] else ("失败" if zh else "miss")
        names = [k for k in DISPLAY if actions.get(k) == action]
        print(f"  {action:8} {label}  {outcome['end_frame'] / HZ:5.2f} s   {', '.join(names) or '-'}")
    reasons = {
        "quiet": ("No alert. Skip both votes.", "误差比未超过 1，跳过两次建议。"),
        "agreed": ("Both orders chose the same action.", "两种顺序选择相同。"),
        "fallback": ("Votes differed. Use the JEPA threshold.", "两序不一致，使用 JEPA 阈值。"),
        "disagree": ("Votes differed. Use geometry.", "两序不一致，使用几何检查。"),
        "veto": ("Geometry blocked the agreed action.", "几何检查拦下了两序一致的动作。"),
    }
    print("mixed ->", actions["mixed"], "|", reasons[record["mixed_reason"]][int(zh)])


def print_summary(report, zh):
    n, branches = report["decisions"], report["recorded_branches"]
    if zh:
        print(f"用 {n} 个决策点、{branches} 条已录制分支重新计算选择。每行与 mixed 配对。")
        print("mixed 结合 JEPA 和 Fast-RUA，G1 还会做几何检查。")
        print("  策略      成功     改选  挽回    误伤  均成功  省时(秒)")
    else:
        print(f"Recompute choices on {n} decisions and {branches} recorded branches.")
        print("mixed combines JEPA and Fast-RUA. G1 also checks the grasp geometry.")
        print("Compare each row with mixed. Count wins and losses for the row.")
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
        print("\n仅对双方均成功的配对计算平均省时。正值表示该行更快。")
        print("Panda 两组共享 24 个起点。G1 是 12 个起点各 5 个条件，同一起点的记录相关。")
        print("复查反例  python -m first_lab --lang zh --case shift-447")
        print("修改 first_lab/my_policy.py 中的 choose(obs)，再看 mine 一行。")
    else:
        print("\nSaved s = mean(mixed time - row time) where both succeeded.")
        print("Panda shares 24 starts. G1 has 12 starts with 5 related cases each.")
        print("Inspect a counterexample with python -m first_lab --case shift-447")
        print("Edit choose(obs) in first_lab/my_policy.py and rerun to compare mine.")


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
    print("EasyEmbodied Lab  |  ZZH  |", "离线分析仿真实录" if zh else "Offline analysis of simulation records")
    if args.case:
        print_case(report, zh)
    else:
        print_summary(report, zh)


if __name__ == "__main__":
    main()
