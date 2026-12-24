"""Run several LIBERO Spatial tasks with one set of workers and task-specific calibration."""
import argparse
from copy import copy
from dataclasses import asdict
import json
import math
from statistics import median
import signal
import sys

from libero_lab.audit import read_episode
from libero_lab.budget import CallBudget
from libero_lab.capture import Preview
from libero_lab.control import Disturbance
from libero_lab.experiment import get_predictor, models_for
from inference.client import allocate, verify
from paths import DATA, EPISODES, prepare
from libero_lab.pro_layout import task_name, provenance
from libero_lab.worker import experiments, expand_jobs, localized, parse_args


def grasp_onset(predictor):
    """Use only the calibration pool. The test robot never sees the perturbation schedule."""
    times = []
    for uid in predictor.meta["train"] + predictor.meta["validation"]:
        info, trace = read_episode(uid)
        if (not info["success"] or info["task"] != predictor.meta["task"] or
                info["fault"]["kind"] != "none" or info["intervention"]):
            raise ValueError(f"Expected an undisturbed calibration trial: {uid}")
        close = [row["command"][6] > 0 for row in trace[1:]]
        first = next((t for t in range(len(close)-2) if all(close[t:t+3])), None)
        if first is not None:
            times.append(first)
    if len(times) < 3:
        raise ValueError("No reliable closing event. Use an explicit --fault-at instead")
    onset = 5 * math.ceil(median(times)/5) + 5
    if not 0 <= onset <= 200:
        raise ValueError("Calibrated onset lies outside the evaluation window")
    return onset


def prior_runs(tags):
    completed = {}
    for path in sorted((DATA/"experiments").glob("20*/report.json")):
        group = json.loads(path.read_text())
        if group["tag"] not in tags:
            continue
        info = json.loads((EPISODES/group["group"]/"meta.json").read_text())
        key = (group["tag"], group["task"], group["seed"], info["fault"]["kind"])
        if key in completed:
            raise ValueError(f"Duplicate completed trial {key}")
        completed[key] = info
    return completed


def check_match(job, info, predictor):
    """Reject unrelated runs with the same label instead of silently adding them to a cohort."""
    task = task_name(job.task,job.layout)
    expected = dict(task=task, trial=f"{task_name(job.task)}/{job.seed}/{job.noise}", policy=job.policy,
                    layout_info=provenance(job.task) if job.layout=="swap" else None,
                    tag=job.tag, monitor=job.monitor, gate=job.gate, branch="live",
                    calibration_id=predictor.meta["id"] if predictor else None,
                    fast_preview=job.preview,
                    fault=asdict(Disturbance(job.fault, job.fault_at, job.fault_steps, job.magnitude)))
    if job.fault == "decoy":
        from libero_lab.sim import TASKS
        expected["decoy"] = TASKS[job.decoy_task].replace("_", " ")
    diff = [k for k,v in expected.items() if info.get(k) != v]
    if job.monitor == "adaptive" and info.get("confirm_order", False) != job.confirm_order:
        diff.append("confirm_order")
    if job.monitor == "adaptive" and info.get("keep_on_abstain", False) != job.keep_on_abstain:
        diff.append("keep_on_abstain")
    if diff:
        raise ValueError(f"Existing trial {info['id']} differs in {diff}. Use another tag.")


def build_jobs(argv):
    p = argparse.ArgumentParser(prog="./lab suite", allow_abbrev=False,
        description=__doc__, epilog="Other flags are inherited from ./lab run. Use a unique --tag.")
    p.add_argument("--tasks", required=True, help="all, or a list such as 0,2,5")
    p.add_argument("--at-grasp", action="store_true", help="Use the frozen successful calibration pool to set each onset")
    p.add_argument("--resume", action="store_true", help="Skip compatible, completed trials under this tag")
    p.add_argument("--budget-per-100", type=int, help="Max extra resamples and RUA calls per 100 adaptive trials")
    p.add_argument("--pace-budget", action="store_true", help="Unlock up to 2 calls initially, then accrue at the specified rate")
    config, other = p.parse_known_args(argv)
    if config.pace_budget and config.budget_per_100 is None:
        p.error("--pace-budget requires --budget-per-100")
    if any(v.split("=")[0] == "--task" for v in other):
        p.error("Specify --tasks only")
    if config.at_grasp and any(v.split("=")[0] == "--fault-at" for v in other):
        p.error("Choose --at-grasp or --fault-at")
    if config.tasks == "all":
        tasks = list(range(10))
    else:
        try:
            tasks = [int(n) for n in config.tasks.split(",")]
        except ValueError:
            p.error("Expected task indices, e.g. 0,2,5")
        if len(tasks) != len(set(tasks)) or any(not 0 <= t <= 9 for t in tasks):
            p.error("Choose unique task indices 0..9")
    work, predictors = [], {}
    for task in tasks:
        args = parse_args([*other, "--task", str(task)])
        if args.policy == "script" or not args.tag or args.branches:
            p.error("Provide a learned policy, --tag and complete episodes. Use ./lab run for forks.")
        predictor = predictors[task] = get_predictor(args)
        if config.at_grasp:
            if not predictor:
                p.error("--at-grasp requires a calibrated monitor")
            args.fault_at = grasp_onset(predictor)
            print(f"Task {task}  onset {args.fault_at}", flush=True)
        for group in expand_jobs(args):
            for seed in range(group.seed, group.seed+group.episodes):
                job = copy(group)
                job.seed, job.episodes = seed, 1
                work.append(job)
    existing = prior_runs({job.tag for job in work})
    budget = None
    if config.budget_per_100 is not None:
        size = sum(j.monitor == "adaptive" for j in work)
        if not size or not 0 <= config.budget_per_100 <= 300:
            p.error("A budget requires --monitor adaptive and a nonnegative rate up to 300")
        budget = CallBudget(config.budget_per_100, size, paced=config.pace_budget)
    todo = []
    seen = set()
    for job in work:
        key = (job.tag, task_name(job.task,job.layout), job.seed, job.fault)
        if key in seen:
            p.error(f"Repeated trial {key}")
        seen.add(key)
        if job.monitor == "adaptive" and budget:
            job.allowance = budget
        if key in existing:
            if not config.resume:
                p.error(f"Existing group {key}. Use a different tag, or --resume for identical settings.")
            check_match(job, existing[key], predictors[job.task])
            if job.monitor == "adaptive":
                info = existing[key]
                if budget:
                    if any(j.monitor == "adaptive" for j in todo):
                        p.error("Budgeted trials must resume in the original sequential order")
                    choice = (info.get("intervention") or {}).get("choice")
                    budget.restore(info.get("budget"), choice, info["rua_calls"])
                elif info.get("budget"):
                    p.error("Resume using the original --budget-per-100")
        else:
            todo.append(job)
    if config.resume and set(existing) - seen:
        p.error("Tag includes other completed runs. Resume the entire original cohort.")
    if budget:
        print(f"Budget  {budget.spent} spent / {budget.capacity} allowed extra calls")
    print(f"Suite  {len(todo)} remaining / {len(work)} planned", flush=True)
    return todo


def main():
    prepare()
    args = sys.argv[1:]
    preflight = bool(args and args[0] == "_preflight")
    try:
        jobs = build_jobs(args[1:] if preflight else args)
        if not jobs:
            return
        if preflight:
            names = list(dict.fromkeys(n for j in jobs for n in models_for(j)))
            for n in names:
                verify(n)
            cards = allocate(names, jobs[0].gpu)
            print(localized("Planned devices  ", "预计使用  ") + " · ".join(f"{k} GPU {v['index']}" for k,v in cards.items()))
            return
    except (FileNotFoundError, RuntimeError, ValueError) as exc:
        raise SystemExit(str(exc)) from exc
    stopping = False
    def stop(signum, frame):
        nonlocal stopping
        stopping = True
    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    feed = Preview()
    try:
        experiments(jobs, feed, lambda: stopping)
    except Exception as error:
        feed.publish(dict(type="status", status="error", message=localized(
            f"Batch stopped ({type(error).__name__}). See batch.log.",
            f"批次中止 ({type(error).__name__})，请查看 batch.log")))
        raise
    finally:
        feed.close()


if __name__ == "__main__":
    main()
