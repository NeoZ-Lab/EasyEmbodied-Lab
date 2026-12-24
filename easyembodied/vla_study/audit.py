"""Check the fixed protocol and every recorded step using only the standard library. Author ZZH."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime
import json
from math import dist, isclose, isfinite
from pathlib import Path
import re
from statistics import NormalDist, mean, median, quantiles

from .protocol import HERE, HORIZONS, PINS, STRIDES, check, digest, file_hash, plan, write


def _sha(text):
    return isinstance(text, str) and re.fullmatch("[0-9a-f]{64}", text) is not None


def _number(value):
    return type(value) in (float, int) and isfinite(value)


def _vector(values, size):
    return isinstance(values, list) and len(values) == size and all(map(_number, values))


def _error(stats, normalized, raw):
    return max(abs(z * scale + offset - x) for z, scale, offset, x in
               zip(normalized, stats["std"], stats["mean"], raw, strict=True))


def _sensors(frame):
    return {k: frame[k] for k in ("tick", "state", "image_sha256")}


def _untimed(frame):
    return {k: v for k, v in frame.items() if k != "select_ms"}


def episode(row, spec, stats):
    name = spec["id"]
    check(digest(row["spec"]) == digest(spec) and row["instruction"].strip() and _sha(row["reset_sha256"])
          and _sha(row["bddl_sha256"]), f"{name} task identity")
    frames, native = row["frames"], row["native"]
    n, stride = len(frames) - 1, spec["stride"]
    check(len(native["per_episode"]) == 1 and 0 < n <= spec["limit"], f"{name} duration")
    ep, totals = native["per_episode"][0], native["aggregated"]
    ok = ep["success"]
    check(type(ok) is bool and (ok or n == spec["limit"]) and ep["episode_ix"] == 0
          and ep["seed"] == spec["env_seed"] and ep["sum_reward"] == ep["max_reward"] == float(ok)
          and totals["n_episodes"] == 1 and totals["n_success"] == int(ok)
          and totals["pc_success"] == 100 * int(ok) and totals["avg_sum_reward"] == float(ok)
          and totals["avg_max_reward"] == float(ok) and _number(totals["eval_s"])
          and totals["eval_s"] > 0, f"{name} native evaluator")
    # eval_policy is called with exactly one synchronous episode each time.
    # These are the two possible 95% Wilson bounds, expressed as percentages.
    single = 100 / (1 + NormalDist().inv_cdf(.975) ** 2)
    interval = [single, 100.] if ok else [0., 100. - single]
    check(_vector(totals["pc_success_ci95"], 2) and
          all(isclose(a, b, abs_tol=1e-9) for a, b in zip(totals["pc_success_ci95"], interval, strict=True)),
          f"{name} native confidence bounds")
    generated, queued = [], []
    outside = 0
    by_axis = [0] * 7
    max_error = 0
    chunk = None
    for t, frame in enumerate(frames):
        where = f"{name} tick {t}"
        check(type(frame["tick"]) is int and frame["tick"] == t and _vector(frame["state"], 8)
              and isinstance(frame["image_sha256"], list) and len(frame["image_sha256"]) == 2
              and all(map(_sha, frame["image_sha256"])), f"{where} sensors")
        if t == n:
            check(frame == _sensors(frame), f"{where} terminal action")
            break
        hit = ok and t == n - 1
        check(frame["terminated"] is hit and frame["success"] is hit and frame["reward"] == float(hit)
              and frame["truncated"] is (t + 1 == spec["horizon"]), f"{where} simulator result")
        check(_number(frame["select_ms"]) and frame["select_ms"] > 0 and _vector(frame["action"], 7)
              and _vector(frame["model_action"], 7) and _vector(frame["normalized_state"], 8),
              f"{where} policy output")
        fresh = t % stride == 0
        check(all((key in frame) == fresh for key in ("chunk", "noise_seed", "noise_sha256")),
              f"{where} queue boundary")
        if fresh:
            chunk = frame["chunk"]
            check(frame["noise_seed"] == spec["noise_base"] + t and _sha(frame["noise_sha256"])
                  and len(chunk) == 50 and all(_vector(x, 7) for x in chunk), f"{where} generation")
        check(frame["model_action"] == chunk[t % stride], f"{where} command is absent from the queue")
        max_error = max(max_error,
                        _error(stats["action"], frame["model_action"], frame["action"]),
                        _error(stats["observation.state"], frame["normalized_state"], frame["state"]))
        check(max_error < 1e-6, f"{where} normalization mismatch")
        bounds = [abs(x) > 1 for x in frame["action"]]
        outside += any(bounds)
        for axis, flag in enumerate(bounds):
            by_axis[axis] += flag
        (generated if fresh else queued).append(frame["select_ms"])
    select_ms = sum(generated) + sum(queued)
    check(select_ms <= totals["eval_s"] * 1000 + 1, f"{name} selection time exceeds evaluation time")
    return dict(id=name, case=spec["case"], suite=spec["suite"], stride=stride, ok=ok, steps=n,
                failure=None if ok else ("short_test" if n < spec["horizon"] else "horizon"),
                calls=len(generated), outside_unit_box=outside, outside_by_axis=by_axis, max_transform_error=max_error,
                select_ms=select_ms, eval_s=totals["eval_s"],
                start_sha256=digest(_sensors(frames[0])), terminal_sha256=digest(frames[-1]),
                command_sha256=digest([x["action"] for x in frames[:-1]]),
                trace_sha256=digest([_untimed(x) for x in frames]))


def paired(a, b):
    """Compare actual common prefixes. Only align draws when both sides infer."""
    case = a["spec"]["case"]
    fields = ("case", "suite", "task_id", "reset", "horizon", "env_seed", "noise_base", "limit")
    check(all(a["spec"][k] == b["spec"][k] for k in fields) and
          all(a[k] == b[k] for k in ("instruction", "reset_sha256", "bddl_sha256")),
          f"{case} task or reset differs")
    one, two = a["frames"], b["frames"]
    prefix = min(a["spec"]["stride"], b["spec"]["stride"], len(one) - 1, len(two) - 1)
    check(all(_sensors(x) == _sensors(y) for x, y in zip(one[:prefix + 1], two[:prefix + 1], strict=True))
          and all(_untimed(x) == _untimed(y) for x, y in zip(one[:prefix], two[:prefix], strict=True)),
          f"{case} initial observations or common commands differ")
    shared, first, different = 0, None, 0
    for t, (x, y) in enumerate(zip(one[:-1], two[:-1])):
        if "chunk" in x and "chunk" in y:
            check(x["noise_sha256"] == y["noise_sha256"], f"{case} different noise at tick {t}")
            shared += 1
        if x["action"] != y["action"]:
            if first is None:
                first = t
            different += 1
    positions = [1000 * dist(x["state"][:3], y["state"][:3]) for x, y in zip(one, two)]
    first_position = next((t for t, gap in enumerate(positions) if gap > 0), None)
    return dict(common_prefix=prefix, first_different_tick=first, shared_draws=shared,
                first_position_difference=first_position,
                first_position_gap_mm=None if first_position is None else positions[first_position],
                max_position_gap_mm=max(positions), max_position_gap_tick=positions.index(max(positions)),
                last_common_position_gap_mm=positions[-1],
                changed_steps=different, aligned_steps=min(len(one), len(two)) - 1)


def _read(path):
    def unique(fields):
        data = dict(fields)
        check(len(data) == len(fields), f"Duplicate JSON key in {path.name}")
        return data

    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)


def _manifest(design, manifest, complete):
    check(type(design["smoke"]) is bool and
          digest(plan(smoke=design["smoke"])) == manifest["plan_sha256"] == digest(design),
          "Different protocol")
    check(complete["manifest_sha256"] == digest(manifest) and
          datetime.fromisoformat(complete["finish_utc"]) > datetime.fromisoformat(manifest["start_utc"]),
          "Wrong manifest or finish time")
    gpu = manifest["gpu"]
    check(gpu["device"] == "cuda:0" and gpu["name"] and gpu["cuda"] and _sha(gpu["uuid_sha256"])
          and gpu["allocator_limit_gib"] == 10 and manifest["torch_deterministic"] is True
          and 0 < complete["peak_allocated"] <= complete["peak_reserved"] <= 10 * 1024 ** 3,
          "GPU evidence inconsistent")
    check(manifest["parameters"] == 450046176 and manifest["renderer"] == "Mesa software EGL"
          and manifest["rename"] == {"observation.images.image": "observation.images.camera1",
                                     "observation.images.image2": "observation.images.camera2"},
          "Unexpected model or simulator")
    versions = manifest["versions"]
    check(versions["lerobot"] == "0.7.1" and versions["hf-libero"] == "0.1.6"
          and versions["mujoco"] == "3.3.7" and versions["robosuite"] == "1.4.0"
          and "+cu" in versions["torch"] and "+cu" in versions["torchvision"],
          "Simulator version or CUDA build differs")
    sources = manifest["sources"]
    check(set(sources) == {"__init__.py", "__main__.py", "protocol.py", "runner.py"}
          and all(map(_sha, sources.values())) and manifest["runner_sha256"] == digest(sources),
          "Runner source mismatch")
    check(set(complete["episodes"]) == {spec["id"] + ".json" for spec in design["runs"]},
          "Incomplete episode list")
    return sorted(name for name, value in sources.items() if file_hash(HERE / name) != value)


def _condition(stride, rows, metrics):
    selected = [r for r in rows if r["spec"]["stride"] == stride]
    group = [metrics[r["spec"]["id"]] for r in selected]
    calls = [f["select_ms"] for r in selected for f in r["frames"][:-1] if "chunk" in f]
    queued = [f["select_ms"] for r in selected for f in r["frames"][:-1] if "chunk" not in f]
    n, successes = len(group), sum(m["ok"] for m in group)
    steps = sum(m["steps"] for m in group)
    check(len(calls) + len(queued) == steps, "Incorrect number of policy calls")
    return dict(stride=stride, replans_per_sim_second=20 / stride, n=n, successes=successes,
                horizon_failures=n - successes, steps=steps, calls=len(calls), queued=len(queued),
                outside_unit_box=sum(m["outside_unit_box"] for m in group),
                outside_by_axis=[sum(m["outside_by_axis"][i] for m in group) for i in range(7)],
                eval_s=sum(m["eval_s"] for m in group), calls_per_100_steps=100 * len(calls) / steps,
                median_generate_ms=median(calls), p95_generate_ms=quantiles(calls, n=100, method="inclusive")[94],
                median_queue_ms=median(queued) if queued else None,
                select_ms_per_control=(sum(calls) + sum(queued)) / steps,
                fresh_over_50ms=sum(ms > 50 for ms in calls))


def _contrast(stride, pairs):
    """Tabulate all matched outcomes. Never treat a timeout as a fast success."""
    a = [p["conditions"]["10"] for p in pairs]
    b = [p["conditions"][str(stride)] for p in pairs]
    wins, losses, both_ok, both_miss = [], [], [], []
    savings, extra_ms = [], []
    for p, ref, alt in zip(pairs, a, b, strict=True):
        if ref["ok"] and alt["ok"]:
            both_ok.append(p["case"])
            savings.append(ref["steps"] - alt["steps"])
        elif ref["ok"]:
            losses.append(p["case"])
        elif alt["ok"]:
            wins.append(p["case"])
        else:
            both_miss.append(p["case"])
        extra_ms.append(alt["select_ms"] / alt["steps"] - ref["select_ms"] / ref["steps"])
    comparisons = [p["vs_10"][str(stride)] for p in pairs]
    # Descriptive sensitivity to an entire task, with its three starts kept together.
    left_out = {suite: mean(int(alt["ok"]) - int(ref["ok"]) for ref, alt in zip(a, b, strict=True)
                            if ref["suite"] != suite) for suite in HORIZONS}
    return dict(reference=10, stride=stride, wins=wins, losses=losses, both_succeeded=both_ok,
                both_failed=both_miss, success_delta=(len(wins) - len(losses)) / len(pairs),
                exploratory_delta_omitting_task=left_out,
                changed=sum(p["changed_steps"] > 0 for p in comparisons),
                shared_draws=sum(p["shared_draws"] for p in comparisons),
                step_savings_both_succeeded=savings,
                mean_step_savings_both_succeeded=mean(savings) if savings else None,
                paired_mean_select_ms_per_control_delta=mean(extra_ms))


def _repeat(first, again, metrics):
    check(all(first[k] == again[k] for k in ("instruction", "reset_sha256", "bddl_sha256")),
          "Repeat task or reset differs")
    check(first["frames"] != again["frames"], "Repeat is identical even in timing")
    ref, rerun = (metrics[r["spec"]["id"]] for r in (first, again))
    return dict(first=ref["id"], repeat=rerun["id"], steps=rerun["steps"], ok=rerun["ok"],
                same_trace=ref["trace_sha256"] == rerun["trace_sha256"],
                same_outcome=ref["ok"] == rerun["ok"], same_start=ref["start_sha256"] == rerun["start_sha256"],
                same_commands=ref["command_sha256"] == rerun["command_sha256"],
                same_terminal=ref["terminal_sha256"] == rerun["terminal_sha256"])


def panel(rows, metrics):
    groups = defaultdict(dict)
    main = [r for r in rows if r["spec"]["role"] == "main"]
    for row in main:
        spec = row["spec"]
        groups[spec["case"]][spec["stride"]] = row
    tasks, pairs = [], []
    for case, group in groups.items():
        ref = group[10]
        comparisons = {str(k): paired(ref, group[k]) for k in (5, 25)}
        paired(group[5], group[25])
        conditions = {str(k): metrics[group[k]["spec"]["id"]] for k in STRIDES}
        pairs.append(dict(case=case, suite=ref["spec"]["suite"], reset=ref["spec"]["reset"],
                          init_sha256=ref["reset_sha256"], conditions=conditions, vs_10=comparisons))
    for suite, horizon in HORIZONS.items():
        subset = [p for p in pairs if p["suite"] == suite]
        n = len(subset)
        check(n == len({p["init_sha256"] for p in subset})
              == len({p["conditions"]["10"]["start_sha256"] for p in subset}) == 3,
              f"{suite} initial states must be distinct")
        refs = [groups[p["case"]][10] for p in subset]
        check(len({r["instruction"] for r in refs}) == len({r["bddl_sha256"] for r in refs}) == 1,
              f"{suite} task changed across starts")
        tasks.append(dict(suite=suite, task_id=0, horizon=horizon, instruction=refs[0]["instruction"],
                          bddl_sha256=refs[0]["bddl_sha256"], n=n,
                          successes={str(k): sum(p["conditions"][str(k)]["ok"] for p in subset)
                                     for k in STRIDES}))
    check(len({t["bddl_sha256"] for t in tasks}) == len(tasks), "Duplicate tasks")
    repeat, = [r for r in rows if r["spec"]["role"] == "repeat"]
    first = groups[repeat["spec"]["case"]][repeat["spec"]["stride"]]
    conditions = {str(k): _condition(k, main, metrics) for k in STRIDES}
    return dict(distinct_starts=len(pairs), main_rollouts=len(main), tasks=tasks, pairs=pairs,
                main_steps=sum(c["steps"] for c in conditions.values()),
                main_calls=sum(c["calls"] for c in conditions.values()),
                conditions=conditions, vs_10={str(k): _contrast(k, pairs) for k in (5, 25)},
                repeat=_repeat(first, repeat, metrics))


def _inspect(folder):
    folder = Path(folder)
    design = _read(folder / "plan.json")
    manifest = _read(folder / "manifest.json")
    complete = _read(folder / "complete.json")
    changed = _manifest(design, manifest, complete)
    if manifest.get("launcher_sha256") != file_hash(HERE.parents[1] / "tools/vla_study.sh"):
        changed.append("tools/vla_study.sh")
    stats_file = folder / "stats.json"
    check(file_hash(stats_file) == PINS["dataset"]["files"]["meta/stats.json"], "Wrong normalization file")
    stats = _read(stats_file)
    names = {p.name for role in ("warmup", "main", "repeat") for p in folder.glob(f"{role}-*.json")}
    check(names == set(complete["episodes"]), "Missing or unlisted episode files")
    rows, metrics, seeds, draws, scored_seeds = [], {}, {}, {}, set()
    for spec in design["runs"]:
        name = spec["id"] + ".json"
        row = _read(folder / name)
        check(digest(row) == complete["episodes"][name], f"{name} digest differs")
        rows.append(row)
        metrics[spec["id"]] = episode(row, spec, stats)
        for frame in row["frames"]:
            if "chunk" in frame:
                seed, noise = frame["noise_seed"], frame["noise_sha256"]
                if spec["role"] == "main":
                    scored_seeds.add(seed)
                check(seeds.setdefault(seed, noise) == noise and draws.setdefault(noise, seed) == seed,
                      f"{name} inconsistent noise identity at tick {frame['tick']}")
    analysis = {k: file_hash(HERE / k) for k in ("audit.py", "cards.py", "viewer.css", "viewer.js", "viewer.html")}
    packages = dict(line.split("==") for line in (HERE / "requirements-cu128.txt").read_text().splitlines()
                    if line and not line.startswith("#"))
    differences = {name: version for name, version in manifest["versions"].items()
                   if packages.get(name) != version}
    result = dict(schema=1, scope="short_test" if design["smoke"] else "native", manifest=manifest,
                  analysis_sha256=digest(analysis), changed_dependencies=differences,
                  all_unique_draws=len(draws), main_unique_draws=len(scored_seeds),
                  protocol={k: v for k, v in design.items() if k != "runs"}, changed_runner_files=changed,
                  finish_utc=complete["finish_utc"], episodes_sha256=digest(complete["episodes"]),
                  peak_allocated=complete["peak_allocated"], peak_reserved=complete["peak_reserved"],
                  normalization_verified=True, max_transform_error=max(m["max_transform_error"] for m in metrics.values()),
                  warmup=metrics[design["runs"][0]["id"]],
                  all_steps=sum(m["steps"] for m in metrics.values()),
                  all_calls=sum(m["calls"] for m in metrics.values()),
                  upstream={k: dict(repo_id=v["repo_id"], revision=v["revision"]) for k, v in PINS.items()})
    if not design["smoke"]:
        result.update(panel(rows, metrics))
    return result, rows


def audit(folder):
    return _inspect(folder)[0]


def report(folder, reports=None):
    result, rows = _inspect(folder)
    if reports:
        from .cards import cards, page, paired_csv
        reports.mkdir(exist_ok=True, parents=True)
        targets = {"summary.json": result}
        if result["scope"] == "native":
            targets["card.json"] = cards(result)
            targets["index.html"] = page(result, rows, targets["card.json"])
            targets["pairs.csv"] = paired_csv(result)
        check(not any((reports / name).exists() for name in targets), "Use a fresh report directory")
        for name, data in targets.items():
            if isinstance(data, str):
                with (reports / name).open("x", encoding="utf-8") as stream:
                    stream.write(data)
            else:
                write(reports / name, data)
    print(json.dumps({k: v for k, v in result.items() if k not in ("pairs", "manifest")}, indent=2))

def _compare_traces(first, second):
    name = first["spec"]["id"]
    check(first["spec"] == second["spec"] and
          all(first[k] == second[k] for k in ("instruction", "reset_sha256", "bddl_sha256")),
          f"{name} mismatched protocol, scene or reset")
    check(first["frames"] != second["frames"], f"{name} identical even in timing")
    for tick, (a, b) in enumerate(zip(first["frames"], second["frames"])):
        x, y = _untimed(a), _untimed(b)
        if x != y:
            return dict(id=name, tick=tick, different=sorted(k for k in x.keys() | y.keys() if x.get(k) != y.get(k)))
    check(len(first["frames"]) == len(second["frames"]), f"{name} missing endpoint")
    return None


def compare_runs(first, second, warmup_only=False):
    """Audit independent outputs before matching their untimed sensor, action and endpoint traces."""
    check(not first.samefile(second), "Provide two different runs")
    a, rows = _inspect(first)
    b, repeated = _inspect(second)
    if warmup_only:
        rows, repeated = rows[:1], repeated[:1]
    check(len(rows) == len(repeated), "Use --warmup-only to compare short and full runs")
    mismatch = []
    for x, y in zip(rows, repeated, strict=True):
        difference = _compare_traces(x, y)
        if difference:
            mismatch.append(difference)
    left, right = a["manifest"], b["manifest"]
    return dict(warmup_only=warmup_only, compared=len(rows), matched=len(rows) - len(mismatch),
                same_trace=not mismatch, first_difference_by_episode=mismatch,
                same_runner=left["runner_sha256"] == right["runner_sha256"],
                same_launcher=left.get("launcher_sha256") == right.get("launcher_sha256"),
                same_versions=left["versions"] == right["versions"],
                same_device=left["gpu"]["uuid_sha256"] == right["gpu"]["uuid_sha256"])
