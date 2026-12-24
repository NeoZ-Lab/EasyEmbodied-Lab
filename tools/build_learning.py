"""Generate the README learning lists and the portable study page. No network access."""
from __future__ import annotations

import argparse
from datetime import date
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
LEARN = ROOT / "learning"
START = "<!-- learning:start -->"
END = "<!-- learning:end -->"
SLUG = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9-]*/[a-zA-Z0-9_.-]+")
ROUTE = (1, 3, 12, 34, 35, 63, 74, 84, 94)

def read():
    entries = json.loads((LEARN / "repositories.json").read_bytes())
    groups = json.loads((LEARN / "stages.json").read_bytes())
    date.fromisoformat(groups["checked"])
    if [e["n"] for e in entries] != list(range(1, 101)) or len(groups["stages"]) != 10:
        raise ValueError("Expected entries 001–100 in ten stages")
    if len({e["id"] for e in entries}) != 100 or len({e["repo"].casefold() for e in entries}) != 100:
        raise ValueError("Duplicate GitHub identity or repository name")
    for e in entries:
        if not SLUG.fullmatch(e["repo"]) or type(e["id"]) is not int or e["id"] <= 0:
            raise ValueError(f"Invalid repository {e!r}")
        for lang in ("en", "zh"):
            task = e[lang]
            if task != task.strip() or not task or any(x in task for x in "\n|<>[]"):
                raise ValueError(f"Invalid exercise {e!r}")
        if not re.search("[一-鿿]", e["zh"]) or re.search("[一-鿿]", e["en"]):
            raise ValueError(f"Check the languages of {e['repo']}")
    for i, stage in enumerate(groups["stages"]):
        if not all(stage[k].strip() for k in ("en", "zh", "goal_en", "goal_zh", "tags")):
            raise ValueError(f"Empty title, goal or tags for stage {i+1}")
        if not stage["focus"] or not all(i * 10 < n <= (i + 1) * 10 for n in stage["focus"]):
            raise ValueError("Focus entries belong to another stage")
    return {**groups, "entries": entries, "route": ROUTE}

def markdown(data, lang):
    zh = lang == "zh"
    route = " → ".join(f"{i:03d}" for i in ROUTE)
    checked = data["checked"]
    if zh:
        out = [
            "## 100 个学习仓库", "",
            "<details>",
            "<summary><strong>展开学习清单，按 10 个阶段选练习</strong></summary>", "",
            "不必从头到尾装完 100 个项目。每个阶段有 10 个仓库，每个仓库配一道能动手验证的小题。"
            "刚开始学 Python 可以从 001 做起。想先弄懂机械臂为什么会抓偏，可以按下面的顺序选做 9 题。", "",
            f"**抓取实验路线**　{route}", "",
            "解压后打开[离线学习清单](learning/index.html)，可以搜题、切换语言、勾选做过的练习。"
            "想学 ROS 2 或四足机器人，可以看看[分方向学习建议](learning/README.md#中文)。", "",
            f"我们在 {checked} 核对了这 100 个公开 GitHub 仓库的链接。题目由本项目设计，我们没有逐个安装所有项目。"
            "请先在仿真里练习，训练环境、权重、硬件和许可要求以各仓库的说明为准。", "",
        ]
        heading = "| 顺序 | 仓库 | 动手做什么 |"
    else:
        out = [
            "## 100 learning repositories", "",
            "<details>",
            "<summary><strong>Browse exercises by topic across 10 stages</strong></summary>", "",
            "Each stage has ten projects with one exercise apiece. If you’re new to Python, start at 001. "
            "To understand how a robot misses a cup, try these nine exercises first.", "",
            f"**Grasp experiment route**　{route}", "",
            "Open the [offline checklist](learning/index.html) in the extracted folder to search, switch languages "
            "and mark your progress. For ROS 2 or legged robots, see [other study paths](learning/README.md).", "",
            f"We checked the links to these 100 public GitHub repositories on {checked}. "
            "We wrote the exercises but haven’t installed every project. Start in simulation and check the "
            "upstream instructions for training, weights, hardware and licenses.", "",
        ]
        heading = "| Step | Repository | Try this |"
    for i, group in enumerate(data["stages"]):
        first = i * 10
        name = f'{first+1:03d}–{first+10:03d} · {group[lang]}'
        out += [
            "<details>",
            f"<summary><strong>{name}</strong></summary>", "",
            group[f"goal_{lang}"], "",
            heading, "| ---: | --- | --- |",
        ]
        for e in data["entries"][first:first+10]:
            repo = e["repo"]
            task = e[lang].replace("vla_lab/paired.csv", "`vla_lab/paired.csv`")
            out.append(f'| {e["n"]:03d} | [{repo}](https://github.com/{repo}) | {task} |')
        out += ["", "</details>", ""]
    out += ["</details>", ""]
    return "\n".join(out)

def make_files(data):
    result = {}
    for filename, lang in (("README.md", "en"), ("README.zh-CN.md", "zh")):
        path = ROOT / filename
        text = path.read_text(encoding="utf-8")
        left, sep, rest = text.partition(START)
        old, end, suffix = rest.partition(END)
        if not sep or not end or START in old or suffix.strip():
            raise ValueError(f"Expected one final {START} ... {END} block in {filename}")
        result[path] = left + START + "\n\n" + markdown(data, lang) + "\n" + END + "\n"

    source = (LEARN / "template.html").read_text(encoding="utf-8")
    tag = "{{LEARNING_DATA}}"
    if source.count(tag) != 1:
        raise ValueError("Missing learning data marker")
    encoded = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    result[LEARN / "index.html"] = source.replace(tag, encoded)
    return result

def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true", help="Verify generated files without writing")
    args = cli.parse_args()
    changed = []
    for path, text in make_files(read()).items():
        if not path.exists() or path.read_bytes() != text.encode():
            changed.append(str(path.relative_to(ROOT)))
            if not args.check:
                path.write_bytes(text.encode())
    if changed and args.check:
        raise SystemExit("Stale files: " + ", ".join(changed) + ". Run python tools/build_learning.py")
    print("100 repositories · 10 stages · 2 languages · " + (", ".join(changed) or "up to date"))

if __name__ == "__main__":
    main()
