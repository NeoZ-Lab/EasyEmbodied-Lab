"""Self-contained teaching page, bilingual tables and source archive. Author ZZH."""
from __future__ import annotations

import argparse
from base64 import b64encode
import csv
import json
from pathlib import Path
import zipfile

from ..vla_study.portable import FILES
from ..vla_study.protocol import check, file_hash, write
from .audit import GROUPS
from .protocol import BANDS, HERE, NOISE, VARIANTS

LABELS = {
    "replay": ["Exact replay", "同输入重放"], "no_text": ["Empty text", "清空指令"],
    "swap_text": ["New prompt", "轮换指令"], "front_black": ["Black front", "前视置黑"],
    "wrist_black": ["Black wrist", "腕视置黑"], "both_black": ["Both black", "双视置黑"],
    "noise": ["Resample only ×3", "仅换噪声 ×3"],
    **{v: [f"Noise draw {i}", f"另采噪声 {i}"] for i, v in enumerate(NOISE, 1)},
}
WINDOWS = [["First", "首步"], ["10th only", "仅第 10 步"], ["First 10", "前 10 步"], ["All 50", "全 50 步"]]


def cards(summary):
    check(summary["scope"] == "open_loop" and not summary["source_changes"], "Need a verified full run")
    n, m = summary["n_starts"], summary["n_frames"]
    header = [["Input change", "输入变化"], *WINDOWS]
    errors, flips = [], []
    for v in GROUPS:
        values = summary["scores"][v]
        errors.append([LABELS[v], *(f"{values[b]['mae']:.4f}" for b in BANDS)])
        flips.append([LABELS[v], *(f"{values[b]['flip']:.2%}" for b in BANDS)])
    return dict(title=["SmolVLA · one frame, different inputs", "SmolVLA · 同一帧改变输入"], cards=[
        dict(title=["How far do commands move?", "动作指令改变了多少？"],
             note=[f"{n} starts, {m} frames, four tasks. Mean absolute change across seven command components.",
                   f"4 个任务的 {n} 个初态，共 {m} 帧。比较七维动作指令的平均绝对差。"],
             columns=header, rows=errors,
             caption=["The policy proposes 50 actions. Its default queue keeps ten. Alternate commands stay offline.",
                      "策略预测 50 步，默认队列保留前 10 步。消融动作只离线比较，未送入仿真。"]),
        dict(title=["When does the gripper switch sides of zero?", "夹爪指令何时跨过零点？"],
             note=["Share of commands that switch between positive and nonpositive gripper values.",
                   "第七维指令在正值与非正值之间切换的比例。"],
             columns=header, rows=flips,
             caption=["Three resamples share each frame. Frames are averaged within a start. No success rate is inferred.",
                      "同一帧的三次噪声重采样先取平均，再按初态内各帧、各初态取平均。不能据此判断成功率。"])
    ])


def _view(folder, summary):
    shots = []
    for spec in summary["design"]["runs"]:
        row = json.loads((folder / (spec["id"] + ".json")).read_text(encoding="utf-8"))
        for tick, capture in row["shots"].items():
            png = [b64encode((folder / name).read_bytes()).decode("ascii") for name in sorted(capture["png"])]
            prompts, commands, seeds = {}, {}, {}
            for v in VARIANTS:
                probe = capture["probes"][v]
                prompts[v] = probe["prompt"]
                commands[v] = probe["command"]
                seeds[v] = probe["noise_seed"]
            shots.append(dict(case=spec["case"], suite=spec["suite"], reset=spec["reset"], tick=int(tick),
                              png=png, prompts=prompts, commands=commands, seeds=seeds))
    return dict(shots=shots, cards=cards(summary)["cards"], labels=LABELS, windows=WINDOWS,
                bands=list(BANDS.values()), variants=VARIANTS, hash=summary["episodes_sha256"])


def export(folder, reports, summary):
    tables = cards(summary)
    names = ("summary.json", "card.json", "metrics.csv", "index.html")
    reports.mkdir(exist_ok=True, parents=True)
    check(folder.resolve() != reports.resolve() and not any((reports / n).exists() for n in names),
          "Use a separate directory with fresh report paths")
    content = json.dumps(_view(folder, summary), allow_nan=False, separators=(",", ":"), ensure_ascii=False)
    html = (HERE / "viewer.html").read_text()
    html = html.replace("__CSS__", (HERE / "viewer.css").read_text()).replace("__JS__", (HERE / "viewer.js").read_text())
    html = html.replace("__DATA__", content.replace("<", r"\u003c"))
    write(reports / names[0], summary)
    write(reports / names[1], tables)
    with (reports / names[2]).open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["case", "tick", "condition", "window", "mae", "arm_mae", "gripper_flip",
                         *(f"mae_{i}" for i in range(1, 8))])
        for start in summary["starts"]:
            for shot in start["shots"]:
                for key, windows in shot["scores"].items():
                    for band, values in windows.items():
                        writer.writerow([start["case"], shot["tick"], key, band, values["mae"],
                                         values["arm_mae"], values["flip"], *values["axis_mae"]])
    with (reports / names[3]).open("x", encoding="utf-8") as stream:
        stream.write(html)


def bundle(destination):
    entries = (*FILES, "docs/vla-inputs.md", "docs/vla-inputs.zh-CN.md", "easyembodied/tests/test_vla_inputs.py",
               *("easyembodied/vla_inputs/" + name for name in (
                   "__init__.py", "__main__.py", "protocol.py", "runner.py", "run.sh",
                   "audit.py", "report.py", "viewer.css", "viewer.js", "viewer.html")))
    files = {name: (HERE.parents[1] / name).read_bytes() for name in entries}
    with zipfile.ZipFile(destination, "x") as archive:
        for name, data in sorted(files.items()):
            item = zipfile.ZipInfo("smolvla-inputs/" + name)
            item.create_system = 3
            item.external_attr = (0o100755 if name.endswith(".sh") else 0o100644) << 16
            archive.writestr(item, data, compress_type=zipfile.ZIP_DEFLATED)
    print(file_hash(destination), destination.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Package the input study and its offline dependencies")
    parser.add_argument("destination", type=Path)
    bundle(parser.parse_args().destination)
