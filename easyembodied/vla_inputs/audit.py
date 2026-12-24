"""Verify native prefixes, controls, masks and per-command outcomes offline. Author ZZH."""
from __future__ import annotations

from datetime import datetime
import json
from statistics import mean

from ..vla_study.audit import _error, _number, _sha, _vector, episode
from ..vla_study.protocol import PINS, check, digest, file_hash
from .protocol import BANDS, BLACK, HERE, NOISE, PROMPTS, VARIANTS, instruction, masks, plan, seed

GROUPS = {v: (v,) for v in VARIANTS if v not in NOISE}
GROUPS["noise"] = NOISE


def contrast(original, alt, start, end):
    """Use unnormalized model commands, without clipping or rolling the simulator forward."""
    check(0 <= start < end <= min(len(original), len(alt)), "Invalid window")
    paired = list(zip(original[start:end], alt[start:end], strict=True))
    axes = [mean(abs(a[i] - b[i]) for a, b in paired) for i in range(7)]
    return dict(mae=mean(axes), arm_mae=mean(axes[:6]), axis_mae=axes,
                flip=mean(int((a[-1] > 0) != (b[-1] > 0)) for a, b in paired))


def aggregate(rows):
    """Average at one level only. Call separately for draws, frames and starts."""
    check(bool(rows), "Missing observations")
    axes = [mean(r["axis_mae"][i] for r in rows) for i in range(7)]
    return dict(mae=mean(r["mae"] for r in rows), arm_mae=mean(r["arm_mae"] for r in rows),
                axis_mae=axes, flip=mean(r["flip"] for r in rows))


def pool(rows):
    return {v: {band: aggregate([row[v][band] for row in rows]) for band in BANDS} for v in GROUPS}


def scores(probes):
    base = probes["replay"]["command"]
    return {key: {band: aggregate([contrast(base, probes[v]["command"], a, b) for v in ids])
                  for band, (a, b) in BANDS.items()} for key, ids in GROUPS.items()}


def _load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _integrity(folder, design, manifest, complete):
    check(digest(plan(design["scope"] == "smoke")) == manifest["plan_sha256"] == digest(design),
          "Unexpected design")
    check(digest(manifest) == complete["manifest_sha256"]
          and datetime.fromisoformat(complete["finish_utc"]) > datetime.fromisoformat(manifest["start_utc"]),
          "Inconsistent run manifest")
    gpu = manifest["gpu"]
    check(gpu["device"] == "cuda:0" and gpu["cuda"] and gpu["name"] and _sha(gpu["uuid_sha256"])
          and gpu["allocator_limit_gib"] == 3 and gpu["deterministic"] is True
          and 0 < complete["peak_allocated"] <= complete["peak_reserved"] <= 3 * 1024**3,
          "GPU evidence inconsistent")
    check(manifest["parameters"] == 450046176 and manifest["renderer"] == "Mesa software EGL"
          and manifest["rename"] == {"observation.images.image": "observation.images.camera1",
                                     "observation.images.image2": "observation.images.camera2"},
          "Model or cameras differ")
    versions = manifest["versions"]
    check(versions["lerobot"] == "0.7.1" and versions["hf-libero"] == "0.1.6"
          and versions["mujoco"] == "3.3.7" and versions["robosuite"] == "1.4.0"
          and "+cu" in versions["torch"] and "+cu" in versions["torchvision"],
          "Unexpected runtime")
    files = {"vla_inputs/run.sh"} | {f"{folder}/{name}.py" for folder in ("vla_study", "vla_inputs")
                                    for name in ("__init__", "__main__", "protocol", "runner")}
    check(files == set(manifest["sources"]) and all(map(_sha, manifest["sources"].values())),
          "Incomplete source list")
    cases = {s["id"] + ".json" for s in design["runs"]}
    expected = cases | {"manifest.json", "stats.json", "plan.json", "complete.json"}
    check(cases == set(complete["episodes"]) and expected == {p.name for p in folder.glob("*.json")},
          "Missing or extra record")
    check(file_hash(folder / "stats.json") == PINS["dataset"]["files"]["meta/stats.json"], "Wrong stats")
    return sorted(name for name in files if file_hash(HERE.parent / name) != manifest["sources"][name])


def verify_probes(probes, spec, tick, frames, stats, token_map):
    where = f"{spec['case']} t={tick}"
    live, replay = frames[tick], probes["replay"]
    check(set(probes) == set(VARIANTS) and BLACK not in live["image_sha256"], f"{where} inputs")
    check(replay["chunk"] == live["chunk"], f"{where} replay differs")
    for i, frame in enumerate(frames[tick:tick + 10]):
        if "action" in frame:
            check(frame["action"] == replay["command"][i], f"{where} replay drive differs")
    draws = set()
    for v, p in probes.items():
        name = f"{where} {v}"
        expected = [BLACK if mask else image for mask, image in zip(masks(v), live["image_sha256"], strict=True)]
        check(p["image_sha256"] == expected and p["normalized_state"] == live["normalized_state"],
              f"{name} mismatched sensors")
        noise = p["noise_sha256"]
        check(seed(spec, tick, v) == p["noise_seed"] and _sha(noise)
              and (noise == live["noise_sha256"]) == (v not in NOISE), f"{name} mismatched noise")
        draws.add(noise)
        text, ids, mask = p["prompt"], p["tokens"], p["attention"]
        check(text == instruction(spec["suite"], v) and len(ids) == len(mask) == 48
              and all(type(i) is int and i >= 0 for i in ids)
              and all(type(i) is bool for i in mask) and mask == sorted(mask, reverse=True)
              and (sum(mask) == 1 if v == "no_text" else sum(mask) > 1), f"{name} language")
        signature = digest([ids, mask])
        check(token_map.setdefault(text, signature) == signature
              and len(set(token_map.values())) == len(token_map), f"{name} tokenizer")
        check(_number(p["select_ms"]) and p["select_ms"] > 0 and p["model_action"] == p["chunk"][0]
              and len(p["chunk"]) == len(p["command"]) == 50, f"{name} model output")
        for z, x in zip(p["chunk"], p["command"], strict=True):
            check(_vector(z, 7) and _vector(x, 7) and _error(stats["action"], z, x) < 1e-6,
                  f"{name} invalid action transform")
    check(len(draws) == 1 + len(NOISE), f"{where} repeated noise draws")
    return draws


def audit(folder):
    design, manifest, complete, stats = [_load(folder / (f + ".json")) for f in ("plan", "manifest", "complete", "stats")]
    changed = _integrity(folder, design, manifest, complete)
    token_map, pngs, draws, resets, starts = {}, set(), set(), set(), []
    for spec in design["runs"]:
        case, name = spec["case"], spec["id"] + ".json"
        row = _load(folder / name)
        check(digest(row) == complete["episodes"][name], f"{name} fingerprint")
        live = row["prefix"]
        summary = episode(live, spec, stats)
        check(live["instruction"] == PROMPTS[spec["suite"]] and live["reset_sha256"] not in resets,
              f"{case} repeated reset or changed instruction")
        resets.add(live["reset_sha256"])
        ticks = [t for t in design["ticks"] if t < summary["steps"]]
        check({str(t) for t in ticks} == set(row["shots"]), f"{case} missing capture")
        shots = []
        for tick in ticks:
            shot = row["shots"][str(tick)]
            new = verify_probes(shot["probes"], spec, tick, live["frames"], stats, token_map)
            check(draws.isdisjoint(new), f"{case} shared noise across frames")
            draws.update(new)
            expected = {f"{case}-{tick}-{n}.png" for n in ("image", "image2")}
            check(expected == set(shot["png"]) and all(file_hash(folder / n) == shot["png"][n] for n in expected),
                  f"{case} invalid camera record")
            pngs.update(expected)
            shots.append(dict(tick=tick, scores=scores(shot["probes"])))
        starts.append(dict(case=case, suite=spec["suite"], reset=spec["reset"], steps=summary["steps"],
                           generations=summary["calls"], trace_sha256=summary["trace_sha256"],
                           reset_sha256=live["reset_sha256"], shots=shots, scores=pool([f["scores"] for f in shots])))
    check(pngs == {p.name for p in folder.glob("*.png")}, "Missing or extra camera record")
    count = sum(len(row["shots"]) for row in starts)
    return dict(schema=1, scope=design["scope"], starts=starts, manifest=manifest, design=design,
                finish_utc=complete["finish_utc"], episodes_sha256=digest(complete["episodes"]),
                peak_allocated=complete["peak_allocated"], peak_reserved=complete["peak_reserved"],
                source_changes=changed, n_starts=len(starts), n_frames=count, n_variants=len(VARIANTS),
                n_replays=count, n_noise_draws=len(draws), n_probe_calls=count * len(VARIANTS),
                n_prefix_calls=sum(row["generations"] for row in starts), n_ticks=sum(row["steps"] for row in starts),
                scores=pool([row["scores"] for row in starts]))


def report(folder, reports):
    result = audit(folder)
    if reports is not None:
        from .report import export
        export(folder, reports, result)
    print(json.dumps({k: result[k] for k in ("scope", "n_starts", "n_frames", "n_probe_calls", "n_prefix_calls",
                                               "n_ticks", "source_changes", "episodes_sha256")}, indent=2))
