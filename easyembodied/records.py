"""Evidence shared by native runners. The first method is the paired reference."""
from __future__ import annotations

from dataclasses import asdict
from hashlib import sha256
from importlib.metadata import PackageNotFoundError, version
import json
from pathlib import Path
import platform
from statistics import mean
from time import perf_counter

from .config import require


def encode(obj):
    return json.dumps(obj, allow_nan=False, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"))


def digest(obj):
    return sha256(encode(obj).encode()).hexdigest()


def local_sources(*files):
    """Identify the legacy code used by a task without exposing checkout paths."""
    root = Path(__file__).resolve().parents[1]
    return {name: sha256((root / name).read_bytes()).hexdigest() for name in files}


def compare(rows, methods):
    """Use within-case contrasts. A different policy name is not an action change."""
    require(rows and len({r["id"] for r in rows}) == len(rows), "Missing or duplicate trials")
    groups = {}
    for r in rows:
        require(set(r["decisions"]) == set(methods), f"Missing decisions in {r['id']}")
        for d in r["decisions"].values():
            require(d["action"] in r["outcomes"] and d["source"] and d["reason"],
                    "A decision needs a source, reason and measured outcome")
        for value in r["outcomes"].values():
            require(type(value["ok"]) is bool and type(value["seconds"]) in (int, float)
                    and value["seconds"] >= 0, "Invalid outcome")
        groups.setdefault(r["group"], []).append(r)
    result = {}
    for group, cases in groups.items():
        result[group] = {}
        for method in methods:
            wins, losses, changed, savings, successful, scores = [], [], [], [], [], []
            for row in cases:
                action = row["decisions"][method]["action"]
                ref = row["decisions"][methods[0]]["action"]
                a, b = row["outcomes"][action], row["outcomes"][ref]
                if "f1" in a:
                    scores.append(a["f1"])
                if a.get("action_sha256", action) != b.get("action_sha256", ref):
                    changed.append(row["id"])
                if a["ok"]:
                    successful.append(a["seconds"])
                if a["ok"] and b["ok"]:
                    savings.append(b["seconds"] - a["seconds"])
                elif a["ok"]:
                    wins.append(row["id"])
                elif b["ok"]:
                    losses.append(row["id"])
            result[group][method] = dict(
                n=len(cases), successes=len(successful), changed=changed, wins=wins, losses=losses,
                both=len(savings), mean_saved_s=mean(savings) if savings else None,
                mean_success_s=mean(successful) if successful else None,
                mean_f1=mean(scores) if scores else None)
    return result


def configuration(cfg):
    return dict(task=cfg.task.name, embodiment=cfg.task.embodiment,
                methods=[x for x in cfg.methods if x != "custom"], seed=cfg.seed,
                device=cfg.device, parameters=asdict(cfg.parameters))


def _versions():
    packages = {"python": platform.python_version(), "platform": platform.system(),
                "machine": platform.machine()}
    for name in ("numpy", "mujoco", "lerobot", "hf-libero", "robosuite",
                 "gymnasium", "torch", "transformers", "torchvision", "datasets"):
        try:
            packages[name] = version(name)
        except PackageNotFoundError:
            pass
    return packages


def paired_digest(rows):
    # Timing and images can differ between machines. This checksum covers per-case decisions
    # and task outcomes only. It makes no claim of bitwise equivalence for full trajectories.
    contrast = [(r["id"], r.get("start"), r["tick"],
                 {name: d["action"] for name, d in r["decisions"].items()},
                 {a: {k: o.get(k) for k in ("ok", "end", "seconds", "f1", "action_sha256", "final")}
                  for a, o in r["outcomes"].items()}) for r in rows]
    return digest(contrast)


def execute(cfg):
    start = perf_counter()
    result = cfg.task.run(cfg)
    rows = result["trials"]
    result["metrics"] = compare(rows, cfg.methods)
    root = Path(__file__).parent
    active = ["__main__.py", "config.py", "records.py"]
    if not cfg.adapter_sha:
        active.extend(name + ".py" for name in (cfg.task.name, *cfg.task.modules))
    source = {name: sha256((root / name).read_bytes()).hexdigest() for name in active}
    result["manifest"] = dict(schema=1, author="ZZH", config=configuration(cfg), methods=cfg.methods,
                              policy_sha256=cfg.policy_sha, adapter_sha256=cfg.adapter_sha,
                              backend=cfg.task.backend, port=cfg.task.port, hz=cfg.task.hz,
                              versions=_versions(), runner_sha256=digest(source), sources=source,
                              paired_sha256=paired_digest(rows), wall_s=round(perf_counter() - start, 6))
    if cfg.model_sha is not None:
        # A trusted loader may switch checkpoints without changing its Python source.
        result["manifest"]["model_sha256"] = cfg.model_sha
    encode(result)
    return result


def save(result, out, lang="en"):
    """Never replace a previous experiment. Publish its index last."""
    file = Path(out)
    template = Path(__file__).with_name("report.html").read_text(encoding="utf-8")
    data = encode(result)
    html = template.replace("__LANG__", lang).replace("__EVIDENCE__", data.replace("<", r"\u003c"))
    file.mkdir(parents=True, exist_ok=False)
    for name, content in (("config.json", encode(result["manifest"]["config"])),
                          ("run.json", data), ("index.html", html)):
        (file / (name + ".part")).write_text(content + "\n", encoding="utf-8")
        (file / (name + ".part")).rename(file / name)
    return file / "index.html"
