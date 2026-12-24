"""Compare two saved policies on the same decisions without re-executing user code. Author ZZH."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from easyembodied.config import read_config, require
from easyembodied.records import compare, encode, paired_digest


def compare_runs(before, after, a="custom", b="custom"):
    """Keep the native action identity when a method has been renamed or edited."""
    meta = []
    for record, method in ((before, a), (after, b)):
        m, rows = record["manifest"], record["trials"]
        require(m["schema"] == 1 and m["paired_sha256"] == paired_digest(rows), "Inconsistent paired hash")
        require(method in m["methods"], f"Choose a saved method from {m['methods']}")
        meta.append(m)
    left, right = meta
    require(all(left[k] == right[k] for k in ("backend", "port", "hz", "adapter_sha256")),
            "Task implementation or frequency differs")
    task = left["config"]["task"]
    require(task != "libero", "For a native repeat use tools/check_libero.py --repeat")
    settings = []
    for m in meta:
        cfg = m["config"]
        params = dict(cfg["parameters"])
        if task == "panda":
            for key in ("prediction", "threshold_mm"):
                params.pop(key, None)
        settings.append((cfg["task"], cfg["embodiment"], cfg["seed"], params))
    require(settings[0] == settings[1], "Different experiment settings or seed")
    pairs = []
    for x, y in zip(before["trials"], after["trials"], strict=True):
        key = x["id"]
        for field in ("id", "group", "family", "start", "tick", "score", "disturbance"):
            require(x.get(field) == y.get(field), f"{key} differs in {field}")
        obs = [dict(row["observation"]) for row in (x, y)]
        if task == "panda":
            # Compare all physical inputs even if one selector cannot see the forecast.
            for item in obs:
                for k in ("ratio", "prompt_peak"):
                    item.pop(k)
            if x["signals"] and y["signals"]:
                require(x["signals"] == y["signals"], f"{key} forecast differs")
        require(obs[0] == obs[1], f"{key} initial observation differs")
        if task in ("lesson", "panda"):
            require(x["outcomes"] == y["outcomes"], f"{key} counterfactual branches differ")
        decisions, endpoints = {}, {}
        for name, row, method in (("A", x, a), ("B", y, b)):
            d = row["decisions"][method]
            p = row["outcomes"][d["action"]]
            decisions[name] = dict(d, action=name)
            endpoints[name] = dict(p, action_sha256=p.get("action_sha256", d["action"]))
        pairs.append(dict(id=key, group=x["group"], decisions=decisions, outcomes=endpoints))
    result = dict(task=task, methods=[a, b], policy_sha256=[m["policy_sha256"] for m in meta],
                  cases=len(pairs), metrics=compare(pairs, ("A", "B")))
    if any("model_sha256" in m for m in meta):
        result["model_sha256"] = [m.get("model_sha256") for m in meta]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--a", default="custom", help="Method in the first report")
    parser.add_argument("--b", default="custom", help="Method in the second report")
    args = parser.parse_args()

    def load(path):
        return read_config(path / "run.json" if path.is_dir() else path)

    try:
        print(encode(compare_runs(load(args.before), load(args.after), args.a, args.b)))
    except (ValueError, OSError, KeyError, TypeError, IndexError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
