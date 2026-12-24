"""Audit paired starts, delegated commands and within-policy camera interventions."""
from __future__ import annotations

import argparse
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
from statistics import median

from paths.legacy import matches_source, matches_sources

from .run import (CONDITIONS, LENGTH, MODELS, NOISE, ROOT, SEEDS, START, TASKS,
                  SOURCES, check, design, file_sha, write)

AUDIT_FILES = ("libero_lab/audit.py", "libero_lab/pro_layout.py", "libero_lab/monitor.py",
               "libero_lab/budget.py")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _inputs(witness, row):
    import numpy as np

    with np.load(witness, allow_pickle=False) as npz:
        obs = {k: npz[k] for k in npz.files}
    check(all(obs[k].shape == (256, 256, 3) and obs[k].dtype == np.uint8 for k in ("front", "wrist"))
          and obs["state"].shape == (8,) and np.array_equal(obs["state"], row["state"])
          and int(obs["key"]) == row["key"] and str(obs["signature"]) == row["signature"],
          "Recorded model inputs and trace disagree")
    check(any(k in str(obs["renderer"]).lower() for k in ("llvmpipe", "softpipe")),
          "Expected a software-rendered image")
    return obs


def _episode(result, policy, task, seed, condition):
    import numpy as np
    from libero_lab import audit
    from paths import DATA, EPISODES

    uid = result["group"]
    check(audit.ID.fullmatch(uid) and len(result["branches"]) == 1 and result["branches"][0]["id"] == uid
          and result == read(DATA / "experiments" / uid / "report.json"),
          "Bad native trial inventory")
    audit.audit(uid)
    meta, trace = audit.read_episode(uid)
    name = f"libero_spatial_t{task}"
    check(meta["task"] == name and meta["trial"] == f"{name}/{seed}/{NOISE}" and meta["seed"] == seed
          and meta["branch"] == "live" and meta["policy"] == policy and set(meta["models"]) == {policy}
          and meta["monitor"] == "off" and meta["rua_calls"] == 0 and not meta["fast_preview"]
          and meta["renderer"] == "cpu" and meta["camera_size"] == 256
          and meta["horizon"] == 220 and meta["video_fps"] == 20
          and meta["fault"] == dict(kind=condition, start=START, length=LENGTH, magnitude=.8)
          and not meta["intervention"] and meta["calibration_id"] is None
          and (meta["success"] or meta["steps"] == 220), "Changed native settings or incomplete episode")
    model = meta["models"][policy]
    check(model["model"] == policy and model["memory_profile"] == "a800-batch1"
          and model["limit_mib"] == 8192 and model["horizon"] == model["steps"] == 10,
          "Unexpected checkpoint runtime")
    calls = [t for t, row in enumerate(trace) if "decision" in row]
    check(calls == list(range(0, meta["steps"], 5)) and all(trace[t]["decision"] == "C" for t in calls)
          and START in calls, "Expected native five-step replanning and no interventions")
    inputs = {t: _inputs(ROOT / "witness" / f"{uid}-{t}.npz", trace[t]) for t in (0, START)}
    with np.load(EPISODES / uid / "features.npz", allow_pickle=False) as f:
        check(f["t"].tolist() == calls and f["z"].shape == (len(calls), 4096)
              and f["q"].shape == (len(calls), 2048 if policy == "pi05-jepa" else 0)
              and all(np.isfinite(f[k]).all() for k in ("z", "q", "actions")), "Readout mismatch")
        features = {k: f[k][[0, calls.index(START)]] for k in ("z", "q", "actions")}
        blocks = f["actions"]
        delivered = np.asarray([r["action"] for r in trace[1:]])
        planned = blocks[:, :5].reshape(-1, 7)[:len(delivered)]
        check(np.array_equal(delivered, planned), "Action dispatch differs from the clipped plan")
    times = [trace[t]["timing"] for t in calls]
    evidence = {k: file_sha(EPISODES / uid / k) for k in ("features.npz", "trace.jsonl", "meta.json")}
    evidence.update({f"input_{t}": file_sha(ROOT / "witness" / f"{uid}-{t}.npz") for t in inputs})
    item = dict(task=task, seed=seed, condition=condition, policy=policy, episode=uid,
                steps=meta["steps"], success=meta["success"], calls=len(calls),
                reset_signature=trace[0]["signature"], trajectory=meta["digest"], evidence=evidence,
                clipped_components=sum(t["clipped"] for t in times),
                peak_mib=max(t["peak_mib"] for t in times))
    return dict(item=item, model=model, prompt=meta["instruction"], inputs=inputs, features=features,
                keys=[trace[t]["key"] for t in calls], times=[t["total_ms"] for t in times],
                history=[row["signature"] for row in trace[:START]],
                action_at_start=trace[START]["action"])


def _distance(x, y):
    import numpy as np

    x, y = x.astype(np.float64), y.astype(np.float64)
    norm = np.linalg.norm(x) * np.linalg.norm(y)
    check(norm > 0, "Empty representation")
    return round(float(1. - x @ y / norm), 12)


def _actions(a, b, i):
    """Compare the five queued commands. xyz is normalized OSC input, not travel distance."""
    import numpy as np

    x, y = (item["features"]["actions"][i, :5].astype(np.float64) for item in (a, b))
    return dict(xyz_rms=float(np.sqrt(np.mean((x[:, :3] - y[:, :3]) ** 2))),
                grip_flips=int(np.sum((x[:, 6] > 0) != (y[:, 6] > 0))),
                changed=not np.array_equal(x, y))


def _same_start(a, b):
    import numpy as np

    n = min(len(a["keys"]), len(b["keys"]))
    x, y = a["inputs"][0], b["inputs"][0]
    check(n > 0 and a["keys"][:n] == b["keys"][:n] and a["prompt"] == b["prompt"]
          and all(np.array_equal(x[k], y[k]) for k in ("front", "wrist", "state", "signature", "key")),
          "Mismatched reset, observations, task or action noise")


def _occlusion(a, b):
    import numpy as np

    _same_start(a, b)
    x, y = a["inputs"][START], b["inputs"][START]
    check(a["history"] == b["history"] and a["action_at_start"] == b["action_at_start"]
          and all(np.array_equal(x[k], y[k]) for k in ("wrist", "state", "key")),
          "Different pre-mask physical history")
    expected = x["front"].copy()
    size = len(expected)
    expected[size // 5:4 * size // 5, size // 5:4 * size // 5] = 80
    check(np.array_equal(expected, y["front"]) and not np.array_equal(expected, x["front"]),
          "Unexpected front-camera mask")
    result = _actions(a, b, 1)
    for key in ("z", "q"):
        if a["features"][key][1].size:
            result[key + "_cosine_distance"] = _distance(*(case["features"][key][1] for case in (a, b)))
    return result


def paired(a, b):
    """Count discordances relative to the first list, preserving all ties."""
    check(len(a) == len(b) > 0, "Unequal matched groups")
    return dict(n=len(a), first=sum(a), second=sum(b),
                wins=sum(not x and y for x, y in zip(a, b)),
                losses=sum(x and not y for x, y in zip(a, b)),
                both=sum(x and y for x, y in zip(a, b)),
                neither=sum(not x and not y for x, y in zip(a, b)))


def _contrasts(results):
    grouped = {}
    for task in (*TASKS, None):
        for condition in (*CONDITIONS, None):
            def choose(policy):
                return [results[policy, t, seed, c]["item"]["success"]
                        for t in TASKS if task is None or task == t for seed in SEEDS
                        for c in CONDITIONS if condition is None or condition == c]
            grouped[f"{task or 'all'}-{condition or 'all'}"] = paired(*(choose(p) for p in MODELS))
    return grouped


def _proof(run):
    item = run["item"]
    return dict(episode=item["episode"], evidence=item["evidence"], trajectory=item["trajectory"],
                frames=item["steps"] + 1, success=item["success"], witness_steps=[0, START],
                implementation=file_sha(ROOT / "design.json"))


def replay():
    """Replay completed native trials in software, including the two raw policy inputs.

    An immutable evidence receipt lets a second invocation resume a partial sweep.
    """
    from libero_lab import audit
    from libero_lab.control import Disturbance
    from libero_lab.experiment import signature
    import numpy as np
    from paths import DATA
    from libero_lab.sim import Simulation
    from libero_lab.snapshot import fingerprint

    folder = ROOT / "replays"
    folder.mkdir(exist_ok=True)
    seen = set()
    for path in sorted((DATA / "experiments").glob("20*/report.json")):
        result = read(path)
        check(path.parent.name == result["group"], "Trial folder mismatch")
        meta, trace = audit.read_episode(result["group"])
        condition, seed, policy = meta["fault"]["kind"], meta["seed"], meta["policy"]
        task = int(meta["task"].rsplit("t", 1)[1])
        key = (policy, task, seed, condition)
        check(policy in MODELS and task in TASKS and seed in SEEDS and condition in CONDITIONS
              and key not in seen, "Unexpected or duplicate native trial")
        seen.add(key)
        run = _episode(result, *key)
        receipt = folder / (meta["id"] + ".json")
        if receipt.exists():
            check(read(receipt) == _proof(run), "Cached replay no longer matches trial")
            continue
        disturbance = Disturbance(**meta["fault"])
        sim = Simulation(task_id=task, seed=seed, size=256)
        try:
            obs = sim.reset(seed, scripted=False)
            for t, row in enumerate(trace):
                if t:
                    obs = sim.step_external(row["action"], row["phase"])
                visible, _ = disturbance.sense(obs)
                check(row["signature"] == signature(visible, fingerprint(sim))
                      and row["success"] == obs["success"] and row["done"] == obs["done"],
                      f"Replay diverged at {meta['id']} step {t}")
                if t in run["inputs"]:
                    check(all(np.array_equal(visible[k], run["inputs"][t][k])
                              for k in ("front", "wrist", "state")), f"Wrong input image or state at {t}")
        finally:
            sim.close()
        write(receipt, _proof(run))
        print("REPLAY", *key, len(trace), meta["id"], flush=True)
    check(seen, "No completed native trials")
    print("Verified replay receipts", len(seen), flush=True)


def _verified_weights():
    """Read the local release inventory only. Small objects use the Git blob format."""
    from paths import CODE, DATA

    info = read(CODE / "inference/weights.json")
    releases = {}
    for name in MODELS:
        release = info[name]
        total = 0
        for rel, (size, expected) in release["files"].items():
            path = DATA / "models" / name / rel
            check(path.stat().st_size == size, f"Incomplete artifact {name}/{rel}")
            digest = hashlib.sha256() if len(expected) == 64 else hashlib.sha1(b"blob %d\0" % size)
            with path.open("rb") as stream:
                for data in iter(lambda: stream.read(4 * 1024**2), b""):
                    digest.update(data)
            check(digest.hexdigest() == expected, f"Unexpected artifact {name}/{rel}")
            total += size
        releases[name] = dict(files=len(release["files"]), bytes=total,
                              repo=release["repo"], revision=release["revision"])
    return releases


def _runtime(cases):
    import numpy as np

    model = cases[0]["model"]
    check(all(c["model"] == model for c in cases), "Model runtime changed across trials")
    times = [ms for case in cases for ms in case["times"]]
    steps = sum(c["item"]["steps"] for c in cases)
    return dict(model=model, calls=len(times), steps=steps, frames=steps + len(cases),
                first_ms=times[0], warm_median_ms=round(median(times[1:]), 3),
                warm_p95_ms=round(float(np.percentile(times[1:], 95)), 3),
                clipped_components=sum(c["item"]["clipped_components"] for c in cases),
                proposed_components=70 * len(times), peak_mib=max(c["item"]["peak_mib"] for c in cases))


def _study():
    from paths import DATA

    grid = [(t, seed, c) for t in TASKS for seed in SEEDS for c in CONDITIONS]
    results = {}
    for policy in MODELS:
        reports = read(ROOT / f"{policy}.json")
        check(len(reports) == len(grid), "Missing or excess policy trials")
        for (t, seed, condition), report in zip(grid, reports):
            case = _episode(report, policy, t, seed, condition)
            uid = report["group"]
            check(read(ROOT / "replays" / f"{uid}.json") == _proof(case),
                  "Missing or mismatched physical replay")
            results[policy, t, seed, condition] = case
    ids = {r["item"]["episode"] for r in results.values()}
    check(len(ids) == len(results)
          and ids == {p.parent.name for p in (DATA / "experiments").glob("20*/report.json")}
          and ids == {p.parent.name for p in (DATA / "episodes").glob("20*/meta.json")},
          "Missing, repeated or unreported trials")
    return results


def _compare(results):
    starts, changes = [], {p: [] for p in MODELS}
    for task in TASKS:
        for seed in SEEDS:
            for condition in CONDITIONS:
                _same_start(*(results[p, task, seed, condition] for p in MODELS))
            initial = [results[p, task, seed, CONDITIONS[0]] for p in MODELS]
            starts.append(dict(task=task, seed=seed, **_actions(*initial, 0)))
            for p in MODELS:
                clean, mask = (results[p, task, seed, c] for c in CONDITIONS)
                check(not _actions(clean, mask, 0)["changed"], "Changed command before masking")
                changes[p].append(dict(task=task, seed=seed, clean=clean["item"]["success"],
                                       masked=mask["item"]["success"], **_occlusion(clean, mask)))
    check(len({r["item"]["reset_signature"] for r in results.values()}) == len(starts),
          "Duplicated distinct benchmark starts")
    interventions = {}
    for policy, rows in changes.items():
        keys = ("xyz_rms", "z_cosine_distance") + (("q_cosine_distance",) if policy == MODELS[1] else ())
        interventions[policy] = dict(
            cases=rows, changed=sum(r["changed"] for r in rows),
            medians={key: median(r[key] for r in rows) for key in keys},
            outcomes=paired([r["clean"] for r in rows], [r["masked"] for r in rows]))
    return dict(success=_contrasts(results), reset_comparison=dict(cases=starts,
                changed=sum(r["changed"] for r in starts),
                median_xyz_rms=median(r["xyz_rms"] for r in starts)), front_mask=interventions)


def check_design(plan, offline=False):
    """Check the recorded source layout without modifying the plan or the inputs."""
    check(matches_sources(plan["sources"], SOURCES), "Changed launcher or native code")
    if not offline:
        current = design()
        check(dict(plan, sources=current["sources"]) == current, "Design, code or inputs changed")


def check_report(stored, calculated):
    """Reconcile provenance separately. All measured fields must still agree exactly."""
    if stored == calculated:
        return
    check("worker.py" in stored["design"]["sources"], "Report mismatch in summary.json")
    check(matches_source(__file__, stored["analysis_sha256"]), "Changed analysis source")
    check(matches_sources(stored["audit_sha256"], AUDIT_FILES), "Changed audit source")
    fields = ("analysis_sha256", "audit_sha256")
    measured = {k: v for k, v in stored.items() if k not in fields}
    check(measured == {k: v for k, v in calculated.items() if k not in fields}, "Report mismatch in summary.json")


def summary(offline=False):
    from paths import CODE, DATA

    plan = read(ROOT / "design.json")
    check_design(plan, offline)
    check(len(set(plan["normalization"].values())) == 1, "Normalization mismatch")
    results = _study()
    runtime = {p: _runtime([v for k, v in results.items() if k[0] == p]) for p in MODELS}
    check(len({r["model"]["gpu"] for r in runtime.values()}) == 1, "Different GPUs")
    rendering = {str(obs["renderer"]) for case in results.values() for obs in case["inputs"].values()}
    check(len(rendering) == 1, "Changed software renderer")
    check(all(len({r["prompt"] for key, r in results.items() if key[1] == task}) == 1 for task in TASKS),
          "Prompt changed across resets of one task")
    metrics = _compare(results)
    if offline:
        # Recompute the recorded scores with NumPy alone. The original installation
        # fingerprints are carried as metadata and are not checked in this mode.
        stored = read(ROOT / "summary.json")
        weights, tokenizer, simulation = (stored[k] for k in ("releases", "tokenizer_sha256", "simulation"))
    else:
        weights = _verified_weights()
        tokenizer = file_sha(DATA / "models/paligemma_tokenizer.model")
        simulation = {p: version(p) for p in ("mujoco", "robosuite", "numpy", "Pillow", "PyOpenGL")}
    for name, release in weights.items():
        model = runtime[name]["model"]
        check(all(model[k] == release[k] for k in ("repo", "revision"))
              and model["openpi_revision"] == plan["openpi"], "Release metadata mismatch")
    return dict(schema=1, author="ZZH", design=plan, releases=weights, renderer=rendering.pop(),
                tokenizer_sha256=tokenizer, simulation=simulation,
                prompts={str(t): results[MODELS[0], t, SEEDS[0], CONDITIONS[0]]["prompt"] for t in TASKS},
                runtime=runtime, episodes=[v["item"] for v in results.values()],
                replayed_frames=sum(r["frames"] for r in runtime.values()),
                analysis_sha256=file_sha(Path(__file__)),
                audit_sha256={k: file_sha(CODE / k) for k in AUDIT_FILES},
                limitations=["Six public task and seed pairs, each repeated with and without a mask.",
                             "Release differences include training choices and cannot isolate a JEPA effect.",
                             "Replay reuses applied commands and runs no inference.",
                             "Timing includes returned probes. No real-time deadline was imposed."], **metrics)


def card(data):
    """Compact bilingual tables for the offline workbench."""
    names = ("π₀.₅", "π₀.₅-JEPA")
    starts = data["reset_comparison"]
    counts = []
    for key, name in (("all-all", ["All", "合计"]), ("all-none", ["Clear", "无遮挡"]),
                      ("all-occlude", ["Masked", "前视遮挡"]), ("4-all", ["Drawer", "抽屉取碗"]),
                      ("5-all", ["Ramekin", "小盅上取碗"])):
        x = data["success"][key]
        counts.append([name, f'{x["first"]}/{x["n"]}', f'{x["second"]}/{x["n"]}',
                       x["wins"], x["losses"], x["both"], x["neither"]])
    outcome = dict(
        title=["Which checkpoint placed the bowl?", "哪个检查点把碗放到了盘子上？"],
        note=["24 native LIBERO rollouts. Six public starts each run clear and masked with both policies. "
              "All matched starts share both camera images, state, prompt and action sampling keys.",
              "在 LIBERO 中重新闭环运行 24 回合。6 个公开起点分别测试无遮挡和前视遮挡。两模型的起始双路图像、状态、指令与采样键一致。"],
        columns=[["Group", "分组"], *names, ["JEPA only", "仅 JEPA 成功"], ["Base only", "仅基线成功"],
                 ["Both", "均成功"], ["Neither", "均失败"]],
        rows=counts,
        caption=["Rows overlap. These two step-29999 releases have different training settings, including "
                 "batch size. This small comparison cannot isolate the effect of JEPA.",
                 "各分组有重叠。两份第 29999 步检查点的训练设置还涉及批量大小等差异。样本很少，无法把差异单独归因于 JEPA。"])
    panel = {(e["task"], e["seed"], e["policy"], e["condition"]): e for e in data["episodes"]}
    episodes = []
    for t in TASKS:
        for seed in SEEDS:
            cases = [panel[t, seed, p, c] for c in CONDITIONS for p in MODELS]
            episodes.append([f"T{t} · {seed}", *(e["steps"] if e["success"] else ["Fail", "失败"] for e in cases)])
    trials = dict(
        title=["Where did an outcome change?", "哪些起点的结果变了？"],
        note=["Numbers give the first successful step. Every failure reached step 220. T4 starts in the "
              "top drawer. T5 starts on a ramekin. Both tasks end on the plate.",
              "数字为首次成功步数。失败均跑满 220 步。T4 从顶层抽屉中取碗，T5 从小盅上取碗，目标均为放上盘子。"],
        columns=[["Task · seed", "任务 · 起点"], ["Base clear", "基线无遮挡"], ["JEPA clear", "JEPA 无遮挡"],
                 ["Base masked", "基线遮挡"], ["JEPA masked", "JEPA 遮挡"]],
        rows=episodes,
        caption=[f'At reset, the first five queued commands differed between policies on {starts["changed"]}/6 '
                 f'starts. Median XYZ RMS difference was {starts["median_xyz_rms"]:.4f} in command units.',
                 f'两模型从相同起点发出的首组五步指令在 {starts["changed"]}/6 个起点上有差异，'
                 f'XYZ 指令均方根差的中位数为 {starts["median_xyz_rms"]:.4f}。'])
    deltas, latency = [], []
    for policy, name in zip(MODELS, names):
        mask = data["front_mask"][policy]
        metric, paired_mask = mask["medians"], mask["outcomes"]
        q = f'{metric["q_cosine_distance"]:.5f}' if "q_cosine_distance" in metric else "—"
        deltas.append([name, f'{mask["changed"]}/6', f'{metric["xyz_rms"]:.4f}',
                       f'{metric["z_cosine_distance"]:.5f}', q, paired_mask["wins"], paired_mask["losses"]])
        r = data["runtime"][policy]
        latency.append([name, r["calls"], r["steps"], f'{r["warm_median_ms"]:.1f}', f'{r["warm_p95_ms"]:.1f}',
                        r["peak_mib"], f'{r["clipped_components"]}/{r["proposed_components"]}'])
    masking = dict(
        title=["How did the same policy respond to a blocked view?", "同一模型怎样应对前视遮挡？"],
        note=["The front image is masked at steps 20–39. At step 20, replay confirms identical history, "
              "wrist image, state and sampling key. Compare the next five queued commands within each policy.",
              "第 20–39 步遮住前视画面中央。重放确认第 20 步前历史相同，此时腕图、状态和采样键也相同。表中比较同一模型接下来排入队列的五步指令。"],
        columns=[["Policy", "模型"], ["Changed", "指令变化"], ["XYZ RMS", "XYZ 均方根差"],
                 ["Visual Δ", "视觉差"], ["Query Δ", "查询差"], ["Gained", "新增成功"], ["Lost", "新增失败"]],
        rows=deltas,
        caption=["Medians over six starts. XYZ is in normalized command units. Visual and query columns show "
                 "cosine distances for pooled features. Only the auxiliary release has query tokens. "
                 "Gains and losses compare final outcomes with the clear view.",
                 "差值取 6 个起点的中位数。XYZ 使用归一化指令单位。视觉差与查询差为池化表征的余弦距离，仅辅助版有查询。新增成功和失败均与无遮挡结局配对。"])
    cost = dict(
        title=["How much inference ran?", "实际调用了多少次模型？"],
        note=["One A800, one checkpoint at a time. The controller replans after five commands out of ten. "
              "Time includes probe return and transport. Each first call is excluded from p50 and p95.",
              "单张 A800 依次加载两个检查点。每次生成十步指令，执行前五步后重规划。延迟包含探针返回与通信，分位数排除每个模型的首次调用。"],
        columns=[["Policy", "模型"], ["Calls", "调用"], ["Steps", "物理步"], "p50 ms", "p95 ms",
                 ["Peak MiB", "峰值 MiB"], ["Clipped", "截断分量"]],
        rows=latency,
        caption=[f'Peak is JAX allocator use. Clipping counts all proposed components. CPU replay verified '
                 f'{data["replayed_frames"]:,} frames from stored commands. Simulation imposed no real-time deadline.',
                 f'峰值为 JAX 分配器用量。截断统计包括提议的全部动作分量。CPU 按已执行指令重放并核对 {data["replayed_frames"]:,} 帧。仿真未规定实时截止时间。'])
    return dict(title=["OpenPI · LIBERO", "OpenPI · LIBERO"], cards=[outcome, trials, masking, cost])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("replay", "report", "verify", "offline"))
    args = parser.parse_args()
    if args.mode == "replay":
        check_design(read(ROOT / "design.json"))
        replay()
        return
    data = summary(offline=args.mode == "offline")
    for name, payload in (("summary.json", data), ("card.json", card(data))):
        target = ROOT / name
        if args.mode == "report" and not target.exists():
            write(target, payload)
        if name == "summary.json":
            check_report(read(target), payload)
        else:
            check(read(target) == payload, f"Report mismatch in {name}")
    print(json.dumps(dict(mode=args.mode, episodes=len(data["episodes"]), frames=data["replayed_frames"],
                          scores=data["success"]["all-all"], sha256=file_sha(ROOT / "summary.json"))))


if __name__ == "__main__":
    main()
