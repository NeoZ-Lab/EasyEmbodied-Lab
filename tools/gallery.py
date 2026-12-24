"""Index completed local experiments without rerunning physics or loading a model. Author ZZH."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from urllib.parse import quote, urlencode

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from easyembodied.config import require
from easyembodied.records import encode, paired_digest


CLASSROOM = {"choice.html": "demo/index.html", "tray.html": "panda_lab/example.html",
             "monitor.html": "vla_lab/monitor.html"}


def describe(folder, *, classroom=False):
    """Project a report onto links to measured examples. No script or file path comes from JSON."""
    result = json.loads((folder / "run.json").read_bytes())
    manifest, rows, evidence = result["manifest"], result["trials"], result["evidence"]
    require(manifest["schema"] == 1 and rows and manifest["paired_sha256"] == paired_digest(rows),
            f"Missing trials or inconsistent paired hash in {folder.name}")
    cfg = manifest["config"]
    task, options = cfg["task"], cfg["parameters"]
    methods = manifest["methods"]
    choices = {"lesson": ("jepa", "mixed"), "panda": ("jepa", "mixed"),
               "piano": ("auto", "retry"), "cartpole": ("angle", "custom")}
    a, b = choices.get(task, (None, None))
    if task == "panda" and options["prediction"] != "control":
        a, b = "reuse", "visual"
    panel = task == "panda" and isinstance(options.get("panel"), dict)
    if panel and options["prediction"] == "control":
        a, b = "visual", "raw_peak"
    if not {a, b} <= set(methods):
        a, b = methods[0], methods[1] if len(methods) > 1 else None
    keys = {t["id"]: t for t in rows}
    primary = keys.get("shift-447") or keys.get("delay6-8-0") or rows[0]

    if panel and b:
        # Pick the first disagreement in recorded order, regardless of which action succeeded.
        primary = next((r for r in rows if r["decisions"][a]["action"] != r["decisions"][b]["action"]), primary)

    def link(row):
        query = dict(case=row["id"], a=a, view="research" if task == "libero" or panel else "learn")
        if task == "lesson":
            del query["case"]
            query.update(view="practice", item=rows.index(row))
            if classroom:
                # Use positions so the quiz URL does not give away the disturbance.
                from tools.build_demo import KEYS
                query["motion"] = ",".join(str(i) for i, x in enumerate(rows) if x["id"] in KEYS)
        if b:
            query["b"] = b
        if task == "piano" and row["disturbance"]:
            query["step"] = max(1, row["disturbance"][0][0] - 5)
        query["from"] = "gallery"
        return "./" + quote(folder.name, safe="") + "/index.html#" + urlencode(query)

    card = dict(task=task, name=folder.name, n=len(rows), methods=len(methods),
                detail=options.get("prediction", ""), origin=evidence["origin"],
                href=link(primary), case=primary["id"])
    if panel:
        card.update(levels=len(options["panel"]["forces"]), starts=options["panel"]["starts"])
    if task == "libero":
        failures = [r for r in rows if not r["outcomes"][a]["ok"]]
        success = next((r for r in rows if r["outcomes"][a]["ok"]), primary)
        card.update(detail=primary["group"], instruction=primary["observation"]["task"],
                    preview=primary["observation"]["images"], ok=len(rows) - len(failures),
                    calls=sum(r["outcomes"][a]["model_calls"] for r in rows),
                    short=evidence["scope"] == "short_test", href=link(success), case=success["id"],
                    loss=link(failures[0]) if failures and success != failures[0] else None)
    return card


def build(root, *, classroom=False):
    folders = sorted(d for d in root.iterdir() if d.is_dir() and not d.is_symlink()
                     and all((d / k).is_file() and not (d / k).is_symlink()
                             for k in ("run.json", "index.html", "config.json")))
    require(folders, "No completed reports. Pass the parent of your run directories")
    cards = [describe(folder, classroom=classroom) for folder in folders]
    order = ("lesson", "panda", "piano", "cartpole", "libero")
    cards.sort(key=lambda c: (order.index(c["task"]) if c["task"] in order else len(order),
                              {"control": 0, "monitor": 1, "off": 2}.get(c["detail"], 3),
                              {"libero_spatial": 0, "libero_object": 1, "libero_goal": 2}.get(
                                  c["detail"].rsplit("-", 1)[0], 3)))
    template = Path(__file__).resolve().parents[1] / "easyembodied" / "gallery.html"
    body = template.read_text(encoding="utf-8").replace("__INDEX__", encode(cards).replace("<", r"\u003c"))
    dest = root / "index.html"
    if dest.exists() or dest.is_symlink():
        raise FileExistsError(f"Gallery already exists at {dest}")
    if classroom:
        # Only bundled self-contained pages. No external source paths from run.json.
        pages = {k: (template.parents[1] / path).read_bytes() for k, path in CLASSROOM.items()}
        extra = root / "classroom"
        extra.mkdir()
        for name, content in pages.items():
            with (extra / name).open("xb") as f:
                f.write(content)
        body = body.replace('<section id="classroom" hidden>', '<section id="classroom">', 1)
    with dest.open("x", encoding="utf-8") as f:
        f.write(body)
    return dest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="A directory containing completed report directories")
    parser.add_argument("--classroom", action="store_true",
                        help="Include the three existing standalone teaching pages and link matching cases")
    args = parser.parse_args()
    try:
        print(build(args.folder, classroom=args.classroom).resolve())
    except (OSError, KeyError, ValueError, TypeError, IndexError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
