"""Run a finite experiment or a demand-driven desktop demo, independent of SSH."""
import argparse
from copy import copy
from collections import deque
from contextlib import nullcontext
import fcntl
import json
import os
import re
import secrets
import signal
import time

from libero_lab.capture import Preview, Recording, encode
from paths import RUN, VIEWERS, EPISODES, prepare


def localized(en, zh):
    return zh if os.environ.get("EMBODIED_LANG") == "zh" else en


def viewers():
    try:
        return time.time() - VIEWERS.stat().st_mtime < 3
    except FileNotFoundError:
        return False


def recorded_demo_seeds(task):
    seen = set()
    for p in EPISODES.glob("20*/meta.json"):
        try:
            info = json.loads(p.read_text())
            if info.get("mode") == "demo" and info.get("task") == task:
                seen.add(info["seed"])
        except (OSError, ValueError, KeyError):
            pass
    return seen


def run_episode(sim, feed, seed, demo, record):
    uid = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + secrets.token_hex(5)
    obs = sim.reset(seed=seed)
    meta = dict(id=uid, task=sim.task, instruction=sim.instruction, seed=seed,
                video_fps=sim.hz, started_at=time.time(), horizon=sim.horizon,
                backend="MuJoCo · LIBERO", mode="demo" if demo else "run",
                policy="scripted_ground_truth", camera_size=sim.size,
                fast_preview=os.getenv("EMBODIED_FAST_PREVIEW", "1") == "1",
                renderer=os.getenv("EMBODIED_RENDERER", "cpu"))
    print("BEGIN", encode(meta), flush=True)
    recent = deque(maxlen=16)
    with Recording(meta, sim.size) if record else nullcontext() as video:
        while True:
            recent.append(time.monotonic())
            rate = (len(recent) - 1) / max(1e-6, recent[-1] - recent[0])
            views = obs.pop("front"), obs.pop("wrist")
            row = dict(type="frame", episode=uid, task=sim.task, seed=seed, instruction=sim.instruction,
                       timestamp=time.time(), fps=round(rate, 2), recording=record,
                       backend=meta["backend"], mode=meta["mode"], stale=False, horizon=sim.horizon,
                       video_time=obs["step"] / sim.hz, video_fps=sim.hz, **obs)
            if video is not None:
                video.write(row, views)
            feed.publish(row, views)
            if obs["done"]:
                break
            obs = sim.step()
    print("END", uid, "step", obs["step"], "success", obs["success"], "saved", record, flush=True)


def worker(args, feed, stopping):
    if args.advanced:
        return experiments(expand_jobs(args), feed, stopping)
    sim = None
    task = f"libero_spatial_t{args.task}"
    seen = recorded_demo_seeds(task) if args.demo else set()
    i = 0
    # A finite experiment owns the preview until its last episode. A demo gives
    # up the slot after each episode, so an experiment only waits for this one.
    slot = (RUN / "producer.lock").open("a")
    try:
        if not args.demo:
            fcntl.flock(slot, fcntl.LOCK_EX)
        while not stopping() and (args.demo or i < args.episodes):
            seed = (args.seed + i) % (3 if args.demo else 50)
            if args.demo:
                # Bootstrap one recording on a new installation, then wait for viewers.
                if (seen or i) and not viewers():
                    time.sleep(0.4)
                    continue
                try:
                    fcntl.flock(slot, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    time.sleep(0.4)
                    continue
            if sim is None:
                feed.publish(dict(type="status", status="waiting", message=localized("Loading the LIBERO two-camera simulation", "正在加载 LIBERO 双相机仿真")))
                from libero_lab.sim import Simulation
                sim = Simulation(seed=seed, task_id=args.task, size=256)
            run_episode(sim, feed, seed, args.demo, not args.demo or seed not in seen)
            seen.add(seed)
            i += 1
            if args.demo:
                fcntl.flock(slot, fcntl.LOCK_UN)
                time.sleep(1.2)
    finally:
        slot.close()
        if sim is not None:
            sim.close()


def expand_jobs(args):
    """Pair all specified conditions by initial state before moving to another seed."""
    if not args.conditions and not args.with_control:
        return [args]
    jobs = []
    for seed in range(args.seed, args.seed+args.episodes):
        for condition in args.conditions or [args.fault]:
            job = copy(args)
            job.fault, job.episodes, job.seed, job.conditions, job.with_control = condition, 1, seed, [], False
            if args.with_control:
                control = copy(job)
                control.monitor, control.tag = "observe", job.tag+"-control"
                jobs.append(control)
            jobs.append(job)
    return jobs


def experiments(jobs, feed, stopping):
    """A batch reserves one data producer and reuses its models across related runs."""
    from libero_lab.experiment import Trial, get_predictor, models_for
    from inference.client import Models
    from libero_lab.sim import Simulation
    requested = list(dict.fromkeys(n for j in jobs for n in models_for(j)))
    # Reject an unavailable calibration before launching any GPU services.
    predictors = {}
    def predictor_for(job):
        key = (job.policy, job.task, job.monitor, job.calibration, job.preview, job.fork_on_alarm)
        if key not in predictors:
            predictors[key] = get_predictor(job)
        return predictors[key]

    def progress(message):
        feed.publish(dict(type="status", status="loading", message=message))

    calibrated = [predictor_for(job) for job in jobs]
    results = []
    n_groups = sum(job.episodes for job in jobs)
    sim = active = None
    with (RUN / "producer.lock").open("a") as slot:
        fcntl.flock(slot, fcntl.LOCK_EX)
        progress(localized("Preparing simulation and models ", "正在准备仿真与模型 ") + " · ".join(requested))
        with Models(requested, jobs[0].gpu, progress) as models:
            try:
                for pos,(job, predictor) in enumerate(zip(jobs, calibrated)):
                    if stopping():
                        break
                    if active != (job.task, job.preview, job.layout):
                        if sim is not None:
                            sim.close()
                        os.environ["EMBODIED_FAST_PREVIEW"] = "1" if job.preview else "0"
                        sim = Simulation(seed=job.seed, task_id=job.task, size=256, layout=job.layout)
                        active = (job.task, job.preview, job.layout)
                        if requested:
                            progress(localized(f"{job.policy} is compiling the first action chunk",
                                             f"{job.policy} 正在准备首个动作块，首次运行需要编译"))
                    for seed in range(job.seed, job.seed + job.episodes):
                        if stopping():
                            break
                        if "rua" in models_for(job):
                            models.ensure_recovery()
                        batch = dict(index=len(results)+1, total=n_groups)
                        results.append(Trial(sim, feed, models, job, seed, predictor, batch=batch).run())
                        if ("rua" in models and getattr(job,"allowance",None) is not None
                                and not any("rua" in models_for(later) for later in jobs[pos:])):
                            # Only the total remaining capacity matters. Paced
                            # credits that unlock later must not cause a release.
                            models.release_recovery()
            finally:
                if sim is not None:
                    sim.close()
    return results


def parse_args(argv=None, allow_demo=False):
    p = argparse.ArgumentParser(prog="./lab run", description=__doc__)
    if allow_demo:
        p.add_argument("--demo", action="store_true")
    else:
        p.set_defaults(demo=False)
    p.add_argument("--seed", type=int, choices=range(50), default=0, metavar="0..49")
    p.add_argument("--task", type=int, choices=range(10), default=5, metavar="0..9")
    p.add_argument("--layout", choices=("standard","swap"), default="standard",
                   help="Use original LIBERO or the pinned LIBERO-Pro swap BDDL and initial states")
    p.add_argument("--episodes", type=int, default=1)
    p.add_argument("--policy", choices=("script", "pi05", "pi05-jepa"), default="script")
    p.add_argument("--gpu", default="auto", help="auto or allowed physical GPU indices, e.g. 2,6")
    p.add_argument("--noise", type=int, default=42, help="Common random stream for action sampling")
    p.add_argument("--preview", action="store_true", help="Lower-cost Mesa lighting for model runs")
    p.add_argument("--monitor", choices=("off", "observe", "adaptive"), default="off")
    p.add_argument("--with-control", action="store_true",
                   help="Run a matched observe-only episode before each adaptive episode, using TAG-control")
    p.add_argument("--calibration", default="auto", help="Name in DATA/calibrations, auto, or none")
    p.add_argument("--gate", choices=("hybrid", "jepa", "short", "motion"), default="hybrid")
    p.add_argument("--confirm-order", action="store_true",
                   help="Require the same tool under reversed option order before executing a motion")
    p.add_argument("--keep-on-abstain", action="store_true",
                   help="Reuse the untouched policy proposal if the first RUA decision issues no motion")
    p.add_argument("--audit-pairs", type=int, default=0, help="Save up to 16 teacher pairs for parity tests")
    p.add_argument("--fault", choices=("none", "shift", "slip", "stall", "occlude", "decoy"), default="none")
    p.add_argument("--decoy-task", type=int, choices=range(10), default=3,
                   help="Alternative instruction used by the decoy actuator (default: bowl on cookie box)")
    p.add_argument("--conditions", help="Run a paired series per seed, e.g. none,shift,slip,stall,occlude")
    p.add_argument("--fault-at", type=int, default=40)
    p.add_argument("--fault-steps", type=int, default=8)
    p.add_argument("--magnitude", type=float, default=.8, help="Signed y command offset for shift")
    point = p.add_mutually_exclusive_group()
    point.add_argument("--fork-at", type=int, help="Branch at a multiple of 5")
    point.add_argument("--fork-on-alarm", action="store_true")
    p.add_argument("--branches", help="Comma list starting with C. A repeats C, S resamples, R invokes RUA")
    p.add_argument("--tag", default="", help="Experiment label for analysis")
    args = p.parse_args(argv)
    if not 1 <= args.episodes <= 50 or (not args.demo and args.episodes + args.seed > 50):
        p.error("choose 1..50 initial states within the range 0..49")
    if not 0 <= args.fault_at < 220 or not 1 <= args.fault_steps <= 220 or not -1 <= args.magnitude <= 1:
        p.error("fault-at must be 0..219, fault-steps 1..220, magnitude -1..1")
    if args.conditions is not None:
        args.conditions = args.conditions.split(",")
        if (args.fault != "none" or set(args.conditions) - {"none", "shift", "slip", "stall", "occlude", "decoy"}
                or len(args.conditions) != len(set(args.conditions))):
            p.error("use unique comma-separated conditions without --fault")
    if args.fault == "decoy" or "decoy" in (args.conditions or []):
        if args.policy == "script" or args.task == args.decoy_task or args.fault_at % 5:
            p.error("decoy requires a learned policy, a different instruction and a 5-step aligned onset")
    if args.monitor != "off" and args.policy != "pi05-jepa":
        p.error("a JEPA monitor requires --policy pi05-jepa")
    if not 0 <= args.audit_pairs <= 16 or (args.audit_pairs and args.monitor == "off"):
        p.error("audit-pairs requires a monitor and a count from 0 to 16")
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,72}", args.calibration) or not re.fullmatch(r"[a-zA-Z0-9_-]{0,72}", args.tag):
        p.error("use letters, numbers, - and _ for calibration and tag")
    if not re.fullmatch(r"auto|[0-9]+(,[0-9]+)*", args.gpu):
        p.error("gpu must be auto or comma-separated indices")
    if args.fork_at is not None and (not 5 <= args.fork_at <= 215 or args.fork_at % 5):
        p.error("fork-at must be 5..215 and divisible by 5")
    if args.fork_on_alarm and args.monitor == "off":
        p.error("fork-on-alarm needs --monitor observe or adaptive")
    if args.with_control and (args.monitor != "adaptive" or args.fork_at or args.fork_on_alarm or
                              not args.tag or len(args.tag) > 64):
        p.error("--with-control requires adaptive full episodes and a tag of 1..64 characters")
    if args.calibration == "none" and (args.monitor == "adaptive" or args.fork_on_alarm):
        p.error("automatic intervention requires fitted thresholds")
    if args.fork_at or args.fork_on_alarm:
        args.branches = (args.branches or ("C,A" if args.policy == "script" else "C,S,R")).split(",")
        allowed = set("CA" if args.policy == "script" else "CASR")
        if (args.branches[0] != "C" or len(args.branches) < 2 or len(set(args.branches)) != len(args.branches)
                or set(args.branches) - allowed):
            p.error("use unique branches starting with C. Script only supports C,A")
    elif args.branches is not None:
        p.error("branches requires --fork-at or --fork-on-alarm")
    else:
        args.branches = []
    args.advanced = bool(args.policy != "script" or args.branches or args.conditions or args.fault != "none"
                         or args.tag or args.layout != "standard")
    if args.layout=="swap":
        from libero_lab.pro_layout import inputs
        try:
            inputs(args.task)
        except (OSError,ValueError) as exc:
            p.error(str(exc))
    if args.demo and args.advanced:
        p.error("demo uses the original script only")
    if args.confirm_order and args.monitor != "adaptive" and "R" not in args.branches:
        p.error("--confirm-order requires --monitor adaptive or an R fork")
    if args.keep_on_abstain and args.monitor != "adaptive" and "R" not in args.branches:
        p.error("--keep-on-abstain requires --monitor adaptive or an R fork")
    if args.policy == "script":
        args.preview = os.getenv("EMBODIED_FAST_PREVIEW", "1") == "1"
    return args


def preflight(argv):
    """Surface local dependency and calibration problems before detaching the batch."""
    args = parse_args(argv)
    if args.policy == "script":
        return
    from libero_lab.experiment import models_for, get_predictor
    from inference.client import verify, allocate
    try:
        names = models_for(args)
        for name in names:
            verify(name)
        get_predictor(args)
        cards = allocate(names, args.gpu)
        print(localized("Planned devices  ", "预计使用  ") + " · ".join(f"{k} GPU {v['index']}" for k,v in cards.items()))
    except (FileNotFoundError, RuntimeError, ValueError) as e:
        raise SystemExit(str(e)) from e


def main():
    args = parse_args(allow_demo=True)
    prepare()
    feed = Preview()
    stop_requested = False
    def request_stop(signum, frame):
        nonlocal stop_requested
        stop_requested = True
    signal.signal(signal.SIGINT, request_stop)
    signal.signal(signal.SIGTERM, request_stop)
    try:
        worker(args, feed, lambda: stop_requested)
    except Exception as error:
        feed.publish(dict(type="status", status="error", message=localized(
            f"Simulation stopped ({type(error).__name__}). Check the server logs.",
            f"仿真停止 ({type(error).__name__})，请检查服务器日志")))
        raise
    finally:
        feed.close()


if __name__ == "__main__":
    main()
