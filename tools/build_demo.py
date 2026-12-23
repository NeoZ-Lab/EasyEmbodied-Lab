"""Build a self-contained, mesh-free viewer using only the Python standard library.

Run without arguments to reuse the public packets already in demo/index.html.
With --models, the input is a directory made by Studio's model_demo exporter.
"""
from __future__ import annotations

import argparse
import base64
import gzip
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "playground" / "static"
DEMO = ROOT / "demo"
SOURCE = DEMO / "src"
PAGE = DEMO / "index.html"
KEYS = ("shift-1", "g1-6", "g1-3", "shift-447", "g1-2", "g1-4", "normal-1", "g1-0")
START = '<script type="application/json" id="lab-records">'
END = "</script>"


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def base64_text(data):
    return base64.b64encode(data).decode("ascii")


def packet(raw, meta):
    if len(raw) != meta["bytes"] or hashlib.sha256(raw).hexdigest() != meta["sha"]:
        raise ValueError("Source bytes differ from the supplied manifest")
    return json.loads(gzip.decompress(raw))


def project(c):
    """Keep measured rigid poses only for the objects drawn in the teaching view."""
    bodies = c["info"]["bodies"]
    names = (["tumbler", "tongs", "kitchen_door"] if c["hand"] else
             ["cup", "hand", "door_block", "tray"])
    offsets = [7 * (bodies.index(key) - 1) for key in names]
    if min(offsets) < 0:
        raise ValueError("Expected moving bodies")

    def compact(frame):
        out = {k: frame[k] for k in ("f", "label", "result", "gap", "probe", "aim") if k in frame}
        out["pose"] = [v for start in offsets for v in frame["pose"][start:start+7]]
        if len(out["pose"]) != 7 * len(names):
            raise ValueError("Missing body in pose")
        return out

    c["info"] = dict(id=c["info"]["id"], seed=c["info"]["seed"], bodies=names)
    c["prefix"] = [compact(s) for s in c["prefix"]]
    for path in c["paths"].values():
        path["tail"] = [compact(s) for s in path["tail"]]
        path.pop("note", None)
    return c


def from_studio(directory):
    config = json.loads((directory / "index.json").read_bytes())
    cases = {}
    if config["schema"] != 1:
        raise ValueError("Unsupported schema")
    for key in KEYS:
        data = (directory / (key + ".bin.gz")).read_bytes()
        c = project(packet(data, config["cases"][key]))
        cases[key] = base64_text(gzip.compress(dump(c).encode(), compresslevel=9, mtime=0))
    weights = {}
    for name in ("home", "g1"):
        data = (directory / "predictors" / (name + ".bin.gz")).read_bytes()
        packet(data, config["weights"][name])
        weights[name] = base64_text(data)
    config["cases"] = {k: {field: config["cases"][k][field] for field in
                          ("id", "topic", "digest", "start", "frame")} for k in KEYS}
    config["featured"] = list(KEYS)
    for r in config["flash"]["runs"]:
        for field in list(r):
            if field not in {"choice", "elapsed_ms", "order", "prompt_sha"}:
                del r[field]
    return {"config": config, "cases": cases, "weights": weights}


def read_payload():
    page = PAGE.read_text(encoding="utf-8")
    if page.count(START) != 1:
        raise ValueError("Embedded records are missing")
    return json.loads(page.split(START)[1].split(END)[0])


def check_payload(data):
    config = data["config"]
    if set(data["weights"]) != {"home", "g1"} or tuple(data["cases"]) != KEYS:
        raise ValueError("Incomplete lesson")
    for name, text in data["weights"].items():
        packet(base64.b64decode(text, validate=True), config["weights"][name])
    for key, text in data["cases"].items():
        raw = gzip.decompress(base64.b64decode(text, validate=True))
        case = json.loads(raw)
        meta = config["cases"][key]
        if any(case[field] != meta[field] for field in meta) or case["id"] != key:
            raise ValueError("Unexpected recording " + key)
        if len(case["latent"]) != 34 or case["frame"] != case["prefix"][-1]["f"]:
            raise ValueError("Forecast length or time mismatch in " + key)
        if any(len(x) != 2 for x in case["ballots"].values()):
            raise ValueError("Missing ballot in " + key)
        for path in case["paths"].values():
            if path["tail"][-1]["f"] != path["end"] or len(path["tail"]) != path["end"] - case["frame"]:
                raise ValueError("Incomplete motion in " + key)
        if re.search(rb"/(?:home|data-store)/[A-Za-z0-9]|Bearer\s+|sk-[a-zA-Z0-9_-]{19,}", raw):
            raise ValueError("Check private fields in " + key)


def build(data):
    check_payload(data)
    template = (SOURCE / "shell.html").read_text(encoding="utf-8")
    css = "\n".join(p.read_text(encoding="utf-8") for p in
                    (STATIC / "base.css", STATIC / "models.css", SOURCE / "demo.css"))
    scripts = [STATIC / (name + ".js") for name in ("i18n", "modelEn", "predictor", "modelroom")]
    scripts += [SOURCE / "drawing.js", SOURCE / "start.js"]
    js = "\n".join(p.read_text(encoding="utf-8") for p in scripts)
    if re.search(r"</script", js, re.I):
        raise ValueError("Unexpected closing script tag")
    for name, value in {
        "ICON": "data:image/svg+xml;base64," + base64_text((STATIC / "emblem.svg").read_bytes()),
        "CSS": css,
        "SCRIPT": js,
        "RECORDS": START + dump(data).replace("<", "\\u003c") + END,
    }.items():
        template = template.replace("{{" + name + "}}", value)
    return template.encode()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--models", type=Path, help="Studio showcase/models directory")
    cli.add_argument("--check", action="store_true", help="Verify without writing")
    args = cli.parse_args()
    data = from_studio(args.models) if args.models else read_payload()
    content = build(data)
    if args.check:
        if PAGE.read_bytes() != content:
            raise SystemExit("Stale demo. Rebuild with python tools/build_demo.py")
    else:
        PAGE.write_bytes(content)
    print(f"demo/index.html   {len(KEYS)} cases   {len(content)} bytes   {hashlib.sha256(content).hexdigest()}")


if __name__ == "__main__":
    main()
