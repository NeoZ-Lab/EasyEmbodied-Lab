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
            "每阶段按建议顺序列出 10 个仓库，每个仓库配一个能检查结果的小练习。"
            "初学者从 001 开始，已掌握的内容可以跳过。只想读懂这次抓取实验，可以走下面的短路线。", "",
            f"**抓取实验路线**　{route}", "",
            "下载后打开 [离线学习清单](learning/index.html)，按编号或关键词搜索，切换中英文，勾选完成进度。"
            "另见[分方向学习建议](learning/README.md#中文)。", "",
            f"于 {checked} 核对了 100 个不同的 GitHub 公开仓库。练习由本项目设计，未逐项安装全部项目。"
            "训练、权重、硬件和许可要求请查看各仓库说明。先在仿真中练习。", "",
        ]
        heading = "| 顺序 | 仓库 | 动手做什么 |"
    else:
        out = [
            "## 100 learning repositories", "",
            "Each stage has ten repositories in a suggested order and one exercise per repository. "
            "Start at 001 or skip familiar topics. To follow the grasp experiment, try the short route below.", "",
            f"**Grasp experiment route**　{route}", "",
            "After downloading, open the [offline checklist](learning/index.html) to search by topic or number, "
            "switch languages and mark progress. See the [study paths](learning/README.md) for other routes.", "",
            f"Checked 100 distinct public GitHub repositories on {checked}. We designed the exercises and verified "
            "the links. We have not installed all 100 projects. Check each upstream project for training, weight, "
            "hardware and license requirements. Practice in simulation first.", "",
        ]
        heading = "| Step | Repository | Try this |"
    for i, group in enumerate(data["stages"]):
        first = i * 10
        name = f'{first+1:03d}–{first+10:03d} · {group[lang]}'
        out += [
            "<details open>" if i == 0 else "<details>",
            f"<summary><strong>{name}</strong></summary>", "",
            group[f"goal_{lang}"], "",
            heading, "| ---: | --- | --- |",
        ]
        for e in data["entries"][first:first+10]:
            repo = e["repo"]
            task = e[lang].replace("vla_lab/paired.csv", "`vla_lab/paired.csv`")
            out.append(f'| {e["n"]:03d} | [{repo}](https://github.com/{repo}) | {task} |')
        out += ["", "</details>", ""]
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
