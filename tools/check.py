"""Validate the portable teaching edition with the Python 3.10+ standard library."""
from __future__ import annotations

import argparse
import base64
import gzip
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from first_lab import evaluation, export
from first_lab.policy import MENUS, references
from panda_lab import report
from tools import build_demo, build_learning, build_monitor

LINK = re.compile(r"\[[^\]\n]*\]\(([^)\n]+)\)")
HEAD = re.compile(r"^#{1,6} +(.+)$", re.MULTILINE)


def require(test, message):
    if not test:
        raise ValueError(message)


def read(path):
    return json.loads((ROOT / path).read_bytes())


def headings(path):
    # The linked headings in this repository use words, spaces and hyphens.
    titles = HEAD.findall(path.read_text(encoding="utf-8"))
    return {re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-") for title in titles}


def check_links():
    folders = ("docs", "first_lab", "panda_lab", "vla_lab", "learning", "demo", ".github", "inference", "playground/proof", ".agents")
    files = sorted(ROOT.glob("*.md"))
    files += [f for folder in folders for f in (ROOT / folder).rglob("*.md")]
    n = 0
    for doc in files:
        text = doc.read_text(encoding="utf-8")
        body = re.sub(r"^```.*?^```[ \t]*$", "", text, flags=re.MULTILINE | re.DOTALL)
        for ref in LINK.findall(body):
            link = urlsplit(ref)
            if link.scheme == "https":
                require(bool(link.netloc) and not link.username, f"Unexpected link in {doc.name}")
                continue
            require(not link.scheme and not link.netloc and not link.path.startswith("/"),
                    f"Expected a relative path or HTTPS in {doc.name} ({ref})")
            path = (doc.parent / unquote(link.path)).resolve() if link.path else doc
            require(path.is_relative_to(ROOT) and path.exists(), f"Broken link in {doc.name} ({ref})")
            if path.suffix == ".md" and link.fragment:
                require(unquote(link.fragment) in headings(path), f"Unknown heading in {doc.name} ({ref})")
            n += 1
    print(f"Docs      {len(files)} Markdown files · {n} local links", flush=True)


def check_learning():
    data = build_learning.read()
    for path, content in build_learning.make_files(data).items():
        require(path.read_bytes() == content.encode(), f"Run python tools/build_learning.py for {path.name}")
        if path.suffix == ".md":
            tail = content.split(build_learning.START)[1]
            listed = re.findall(r"^\| (\d{3}) \| \[([^\]]+)\]\(https://github\.com/([^)]+)\)", tail, re.M)
            expected = [(f"{row['n']:03d}", row["repo"], row["repo"]) for row in data["entries"]]
            require(listed == expected, f"List mismatch in {path.name}")
            sections = len(data["stages"]) + 1  # The list itself and each of its stages.
            require(tail.count("<details>") == tail.count("</details>") == sections,
                    f"Expected a collapsed learning list and stages in {path.name}")
    print("Learning  100 unique repositories · 10 stages · two READMEs and one offline checklist", flush=True)


def check_records():
    data = build_demo.read_payload()
    require(build_demo.PAGE.read_bytes() == build_demo.build(data), "Run python tools/build_demo.py")
    signals = read("first_lab/data/inputs.json")["cases"]
    records, _, outcomes = evaluation.run(lambda obs: MENUS[obs.robot][0])
    decisions = {k: references(v) for k, v in records.items()}
    totals = evaluation.summarize(decisions, outcomes)
    config = data["config"]
    for group, methods in totals.items():
        require(set(methods) == set(config["stats"][group]), f"Missing {group} policy")
        for name, stats in methods.items():
            saved = config["stats"][group][name]
            pair = config["paired"][group][name]
            # The browser compares mixed with the alternative. The CLI reverses the sign.
            require((stats["successes"], stats["n"]) == (saved["ok"], saved["n"])
                    and round(stats["mean_success_s"], 2) == saved["mean"]
                    and stats["both"] == pair["both"] and round(-stats["mean_saved_s"], 3) == pair["saved"]
                    and set(stats["changed"]) == set(pair["changed"])
                    and set(stats["wins"]) == set(pair["harmed"]) and set(stats["losses"]) == set(pair["helped"]),
                    f"Group comparison differs ({group}, {name})")
    for key, packed in data["cases"].items():
        case = json.loads(gzip.decompress(base64.b64decode(packed, validate=True)))
        require(export.extract_input(case) == signals[key], f"Demo inputs differ for {key}")
        require(decisions[key] == {k: v["action"] for k, v in case["methods"].items()},
                f"Demo choices differ for {key}")
        for name, path in case["paths"].items():
            final = outcomes[key][name]
            require((path["ok"], path["end"]) == (final["ok"], final["end_frame"]),
                    f"Demo outcome differs for {key} {name}")
    panda = read("panda_lab/data/reference.json")
    scores = read("panda_lab/data/rua.json")["index"]
    require(set(panda) == {k for k, v in records.items() if v.robot == "panda"}
            and set(scores) == {case["evidence"] for case in panda.values()}, "Panda cache differs")
    for key, case in panda.items():
        require((case["peak"], case["mixed"]) == (records[key].ratio, decisions[key]["mixed"]),
                f"Different gate for {key}")
        for mode, pair in scores[case["evidence"]]["scores"].items():
            vectors = [[table[name] for name in order]
                       for table, order in zip(pair, (MENUS["panda"], MENUS["panda"][::-1]), strict=True)]
            require(vectors == signals[key][mode + "_jepa"], f"Different ballots for {key}")
        for name, path in case["paths"].items():
            require(outcomes[key][name] == dict(ok=path["ok"], end_frame=path["end"]),
                    f"Different reference for {key} {name}")
    n = sum(map(len, outcomes.values()))
    print(f"Records   {len(data['cases'])} demos · {len(records)} decisions · {n} branches · "
          f"{len(panda)} Panda references", flush=True)


def check_example():
    path = ROOT / "panda_lab/example.html"
    raw = path.read_bytes()
    tag = b'<script id="measurement" type="application/json">'
    require(raw.count(tag) == 1, "Missing or repeated Panda measurements")
    data = json.loads(raw.split(tag, 1)[1].split(b"</script>", 1)[0])
    require(raw == report.render(data).encode(), "Panda example is stale. See panda_lab/README.md")
    cases = data["cases"]
    require(data["seed"] == 19 and [c["force"] for c in cases] ==
            [0, .1, .25, .4, .5, .75, .95, 1.06, 1.5], "Unexpected tray experiment")
    require(all(not c["matched"] and c["mixed"] == c["jepa"] for c in cases),
            "Sample should not use recorded RUA scores")
    for threshold, passes, checks in ((1, 9, 7), (12, 9, 3), (20, 6, 0)):
        actions = ["inspect" if c["peak"] > threshold else "reuse" for c in cases]
        n = sum(c["paths"][a]["ok"] for c, a in zip(cases, actions))
        require((n, actions.count("inspect")) == (passes, checks), f"Example differs at {threshold}×")
    print("Panda     9 force settings · 18 paired trajectories · 3 threshold checks", flush=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--physics", action="store_true",
                     help="Also require the pinned Panda environment and locally installed robot assets")
    opts = cli.parse_args()
    if opts.physics:
        from panda_lab import assets, runtime
        problem = runtime.difference(runtime.versions())
        if problem:
            cli.error(problem)
        try:
            assets.verify(assets.directory())
        except (OSError, ValueError) as exc:
            cli.error(f"{exc}. Install the Panda files with python -m panda_lab fetch")
    check_learning()
    check_links()
    check_records()
    check_example()
    require(build_monitor.OUT.read_bytes() == build_monitor.build(), "Run python tools/build_monitor.py")
    print("Monitor   9 pairs · 106 checks · 3 requests · 6 votes", flush=True)
    for directory in ("first_lab/tests", "panda_lab", "tools/tests", "easyembodied/tests"):
        # The default suite must never pick up a different simulator from another project.
        interpreter = [sys.executable, "-B", "-E"]
        if not opts.physics or directory not in ("panda_lab", "easyembodied/tests"):
            interpreter.append("-S")
        subprocess.run([*interpreter, "-m", "unittest", "discover", "-s", directory],
                       cwd=ROOT, check=True)
    result = subprocess.run([sys.executable, "-B", "-I", "-S", "vla_lab/check.py"], cwd=ROOT, check=True,
                            stdout=subprocess.PIPE, encoding="utf-8")
    print(result.stdout.splitlines()[0], flush=True)
    print("Offline checks passed. " + ("Panda physics included." if opts.physics
          else "Use --physics in the Panda environment to run the simulator tests too."))


if __name__ == "__main__":
    main()
