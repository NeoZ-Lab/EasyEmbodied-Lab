"""Offline equal-rank ablations on completed, nonintervening controls. No GPU required."""
import argparse
from collections import defaultdict
import csv
import json
import re

import numpy as np

from libero_lab.audit import read_episode
from libero_lab.calibrate import ridge
from libero_lab.monitor import Predictor, normalized, robot, STRIDE
from paths import DATA, EPISODES
from libero_lab.report import detection_scores, trials


def load_run(meta):
    if (meta["monitor"] != "observe" or meta["intervention"] or meta["branch"] != "live" or
            meta["policy"] != "pi05-jepa"):
        raise ValueError("Use an uninterrupted pi05-jepa observation run")
    with np.load(EPISODES/meta["id"]/"features.npz", allow_pickle=False) as saved:
        data = {k: saved[k].astype(np.float64) for k in saved.files}
    if np.any(data["segment"]) or not np.array_equal(data["t"], np.arange(len(data["t"]))*STRIDE):
        raise ValueError("Interrupted feature sequence")
    return dict(data, info=meta, z=normalized(data["z"]), q=normalized(data["q"]))


def input_view(run, view):
    if view in ("z","q"):
        return run[view]
    return np.concatenate([run["z"],run["q"]], axis=1)


def projection(fit, view, rank):
    a = np.vstack([input_view(r,view) for r in fit])
    mean = a.mean(axis=0)
    _, s, vectors = np.linalg.svd(a-mean, full_matrices=False)
    if (s > 1e-8).sum() < rank:
        raise ValueError("Insufficient training rank")
    return mean, vectors[:rank].T, s[:rank]/np.sqrt(len(a))


def project(proj, value):
    mean, basis, scale = proj
    return ((value-mean) @ basis) / scale


def blocks(run, projections, view, donor=None):
    """Every head predicts the *same* target, changes in image-prefix PCs and robot state."""
    n = len(run["t"]) if donor is None else min(len(run["t"]), len(donor["t"]))
    image = project(projections["z"], run["z"][:n])
    state = np.array([robot(x) for x in run["state"][:n]])
    features = input_view(run,view)[:n] if donor is None else np.concatenate(
        [run["z"][:n], donor["q"][:n]], axis=1)
    latent = project(projections[view],features)
    x = np.stack([Predictor.features(latent[max(0,i-2):i+1], state[i], run["actions"][i])
                  for i in range(n-1)])
    target = np.diff(np.column_stack((image,state)),axis=0)
    return x, target


def swapped_donors(runs):
    """Rotate complete query streams across initial states under the same perturbation."""
    groups, pairs = defaultdict(list), {}
    for run in runs:
        m = run["info"]
        groups[(m["task"], m["fault"]["kind"], m["fault"]["start"], m["fault"]["length"],
                m["fault"]["magnitude"], m.get("decoy"))].append(run)
    for cohort in groups.values():
        cohort.sort(key=lambda r:r["info"]["seed"])
        if len(cohort) < 2:
            continue
        for a,b in zip(cohort, cohort[1:]+cohort[:1]):
            if a["info"]["seed"] == b["info"]["seed"]:
                raise ValueError("Expected distinct paired seeds")
            pairs[a["info"]["id"]] = b
    return pairs


def measure(fit, test, rank, reg):
    projections = {v:projection(fit,v,rank) for v in ("z","q","zq")}
    donors = swapped_donors(test)
    entries = []
    variants = ("copy", "z", "q", "zq", "zq_no_action", "zq_swap")
    for name in variants:
        view = name if name in ("z","q") else "zq"
        with_action = name != "zq_no_action"
        design = [blocks(r, projections, view) for r in fit]
        x, y = map(np.vstack,zip(*design))
        columns = x.shape[1] if with_action else x.shape[1]-35
        head = ridge(x[:, :columns],y,reg)
        for run in test:
            m = run["info"]
            donor = donors.get(m["id"]) if name == "zq_swap" else None
            if name == "zq_swap" and not donor:
                continue
            features, target = blocks(run,projections,view,donor)
            pred = ((features[:, :columns] - head["x_mean"])/head["x_std"]) @ head["weights"] + head["y_mean"]
            if name == "copy":
                pred = np.zeros_like(target)
            delta = pred-target
            image = np.sqrt(np.mean(delta[:,:-4]**2,axis=1))
            position = 1000*np.linalg.norm(delta[:,-4:-1],axis=1)
            grip = 1000*np.abs(delta[:,-1])
            start = m["fault"]["start"]
            due = run["t"][1:len(target)+1]
            mask = (due > start) & (due <= start+20)
            if mask.sum() != 4:
                continue
            entries.append(dict(view=name, id=m["id"], seed=m["seed"], condition=m["fault"]["kind"],
                                donor=donor["info"]["id"] if donor else "", parameters=0 if name=="copy" else
                                int((columns+1)*target.shape[1]), transitions=len(target),
                                window_rmse=float(np.sqrt(np.mean(image[mask]**2))),
                                window_xyz_mm=float(position[mask].mean()), window_grip_mm=float(grip[mask].mean()),
                                peak_visual=float(image[mask].max()), peak_xyz=float(position[mask].max()),
                                peak_grip=float(grip[mask].max())))
    return entries


def summarize(rows):
    clean, detection = [], []
    for name in sorted({r["view"] for r in rows}):
        windows = defaultdict(dict)
        for r in (r for r in rows if r["view"] == name):
            windows[r["condition"]][r["seed"]] = {k:r[k] for k in ("peak_visual","peak_xyz","peak_grip")}
        group = [r for r in rows if r["view"] == name and r["condition"] == "none"]
        if group:
            clean.append(dict(view=name, parameters=group[0]["parameters"], states=len(group),
                              rmse=float(np.sqrt(np.mean([r["window_rmse"]**2 for r in group]))),
                              xyz_mm=float(np.mean([r["window_xyz_mm"] for r in group])),
                              grip_mm=float(np.mean([r["window_grip_mm"] for r in group]))))
        detection.extend(dict(view=name,**score) for score in detection_scores(windows))
    return clean, detection


def analyze(tag, task):
    full = f"libero_spatial_t{task}"
    test, ids = [], set()
    for _,eps in trials(tag):
        meta = eps["live"][0]
        if meta["task"] != full:
            continue
        if not meta["calibration_id"] or meta["in_calibration"]:
            raise ValueError("A disjoint calibrated cohort is required")
        ids.add(meta["calibration_id"])
        test.append(load_run(meta))
    if len(ids)!=1 or len({(r["info"]["seed"], r["info"]["fault"]["kind"]) for r in test}) != len(test):
        raise ValueError("Expected one calibration and one trial per seed/condition")
    reference = Predictor.load(DATA/"calibrations"/(ids.pop()+".npz")).meta
    if not {r["info"]["seed"] for r in test}.isdisjoint(reference["seeds"]):
        raise ValueError("Test seeds overlap calibration")
    training = [load_run(read_episode(uid)[0]) for uid in reference["train"]]
    rows = measure(training,test,reference["rank"],reference["ridge"])
    clean, detection = summarize(rows)
    if not clean:
        raise ValueError("Include complete clean controls for comparison")
    out = DATA/"reports"/tag
    out.mkdir(parents=True,exist_ok=True)
    dest = out/f"features-t{task}"
    with dest.with_suffix(".csv").open("w",newline="") as f:
        writer = csv.DictWriter(f,fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    summary = dict(tag=tag,task=task,calibration=reference["id"],trained_on=reference["train"],
                   evaluation_count=len(test),rank=reference["rank"],ridge=reference["ridge"],
                   window=20,clean=clean,detection=detection)
    dest.with_suffix(".json").write_text(json.dumps(summary,indent=2,allow_nan=False))
    lines = [f"# 等维特征消融 · {tag} · 任务 {task}", "",
             f"在 {len(training)} 个拟合初态上学习投影与岭回归，使用另外 {len(test)} 条只观察轨迹。"
             f"各视觉输入投影到 {reference['rank']} 维，统一预测未来 5 步的图像前缀主成分变化、末端位置变化和夹爪开度变化。"
             "记录每个条件起点之后的 4 个决策时刻。所有指标都来自离线回算，未修改控制策略。","",
             "z 为图像前缀，q 为查询，zq 为融合。copy 预测零变化，zq_no_action 去掉动作，"
             "zq_swap 在同一条件、同一步交换不同初态的完整查询序列，保留真实图像目标。","",
             "## 正常条件的窗口误差", "",
             "| 表征 | 输出头参数 | 初态 | 视觉 RMSE | 末端 mm | 夹爪 mm |", "|---|---:|---:|---:|---:|---:|"]
    for r in clean:
        lines.append("| {view} | {parameters} | {states} | {rmse:.4f} | {xyz_mm:.2f} | {grip_mm:.2f} |".format(**r))
    lines.extend(["", "## 仅用视觉预测误差区分计划扰动和正常窗口", "",
                  "| 条件 | 表征 | 配对数 | AUROC | AP |", "|---|---|---:|---:|---:|"])
    for r in detection:
        if r["signal"]=="peak_visual":
            lines.append("| {fault} | {view} | {n} | {auroc:.3f} | {ap:.3f} |".format(**r))
    lines.extend(["", "扰动能否被识别和干预能否救回任务需要分开解读。查询交换只作事后分析。"
                  "本表的目标统一为 z，在线 e₅ 的目标使用融合特征，因此这两组误差不可直接等同。"])
    dest.with_suffix(".md").write_text("\n".join(lines)+"\n")
    print(dest.with_suffix(".md"))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--tag",required=True)
    p.add_argument("--task",type=int,default=5,choices=range(10))
    args = p.parse_args()
    if not re.fullmatch("[A-Za-z0-9_-]{1,72}",args.tag):
        p.error("Invalid experiment tag")
    analyze(args.tag,args.task)
