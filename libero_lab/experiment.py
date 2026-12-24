"""Record real closed-loop trials, including shared-prefix branch experiments."""
from collections import deque
from dataclasses import asdict, dataclass
import hashlib
import json
import os
import secrets
import time

import numpy as np
from PIL import Image

from libero_lab.capture import Recording, encode, jpeg
from libero_lab.budget import worst_case
from libero_lab.control import Disturbance, sampling_key
from libero_lab.monitor import Predictor
from paths import DATA
from libero_lab.policy import Controller
from libero_lab.snapshot import Snapshot, fingerprint


def uid():
    return time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + secrets.token_hex(5)


def models_for(args):
    if args.policy == "script":
        return []
    names = [args.policy]
    if args.monitor != "off":
        names.append("teacher")
    allowance = getattr(args, "allowance", None)
    can_recover = allowance is None or allowance.capacity-allowance.spent >= worst_case("R")
    if (args.monitor == "adaptive" and can_recover) or "R" in args.branches:
        names.append("rua")
    return names


def calibration(args):
    if args.monitor == "off" or args.calibration == "none":
        return None
    name = args.calibration
    if name == "auto":
        name = f"spatial-t{args.task}" + ("-preview" if args.preview else "")
    return DATA/"calibrations"/(name+".npz")


def get_predictor(args):
    path = calibration(args)
    if path is None or not path.exists():
        if args.monitor == "adaptive" or args.fork_on_alarm or args.calibration not in ("none", "auto"):
            raise ValueError(f"Missing calibration {path}. Collect clean runs first with --monitor observe --calibration none")
        return None
    model = Predictor.load(path)
    cfg = model.meta
    if (cfg["task"], cfg["policy"], cfg["fast_preview"]) != (
            f"libero_spatial_t{args.task}", args.policy, args.preview):
        raise ValueError("Calibration does not match task, policy and rendering settings")
    return model


def signature(obs, state):
    h = hashlib.sha256(state.encode())
    for key in ("front", "wrist", "state", "action"):
        h.update(np.ascontiguousarray(obs[key]).tobytes())
    return h.hexdigest()


@dataclass
class BranchPoint:
    sim: Snapshot
    controller: Controller
    obs: dict
    candidate: object
    prefix: list
    previous: dict

    def archive(self, path):
        controller, candidate = self.controller, self.candidate
        m = controller.monitor
        command = [row["action"] for row, _ in self.prefix[1:]] + [self.obs["action"]]
        meta = dict(trial=controller.trial, instruction=controller.instruction, policy=controller.name,
                    key=candidate.key if candidate else None, segment=m.segment if m else 0,
                    first_alarm=controller.first_alarm, calls=controller.samples, tool_calls=controller.calls,
                    history=list(controller.history), signals=candidate.signals if candidate else {},
                    alarms=sorted(m.prev_alarms) if m else [], streak=m.streak if m else 0)
        extras = dict(front=self.obs["front"], wrist=self.obs["wrist"], context=encode(meta))
        if candidate:
            extras.update(candidate=candidate.actions, **candidate.probes)
        if controller.prev is not None:
            extras["previous_plan"] = controller.prev
        if m and m.pairs:
            extras.update(sources=np.array([p[0] for p in m.pairs]),
                          source_rgb=np.stack([p[2] for p in m.pairs]),
                          predictions=np.stack([p[3] for p in m.pairs]))
        if m and m.latents:
            extras.update(latents=np.stack(m.latents))
        self.sim.save(path, command, **extras)


class Trial:
    def __init__(self, sim, feed, models, args, seed, predictor, *, batch=None):
        self.sim, self.feed, self.args, self.seed, self.models = sim, feed, args, seed, models
        self.batch = batch
        self.allowance = getattr(args, "allowance", None)
        self.budget_offer = None
        self.fault = Disturbance(args.fault, args.fault_at, args.fault_steps, args.magnitude)
        self.group = uid()
        self.folder = DATA/"experiments"/self.group
        self.folder.mkdir(exist_ok=False, parents=True)
        self.fork = None
        self.predictor = predictor
        # Preserve the action noise stream across matched standard and swap trials.
        # The task name and pinned layout fields distinguish their actual scenes.
        self.trial = f"{sim.base_task}/{seed}/{args.noise}"
        self.forking = bool(args.fork_at or args.fork_on_alarm)
        self.saved_pairs = 0
        self.decoy = None
        if args.fault == "decoy":
            from libero_lab.sim import TASKS
            self.decoy = TASKS[args.decoy_task].replace("_", " ")
        self.results = []

    def alternate_block(self, obs):
        # An extra inference with a different object description, using the same scene
        # and common noise as C. Only the actuator receives the substituted actions.
        key = sampling_key(self.trial, obs["step"])
        data = {k: np.asarray(obs[k]) for k in ("front", "wrist", "state")}
        stats, result = self.models[self.args.policy].request(data, key=key, prompt=self.decoy)
        actions = np.clip(result["actions"][:5], -1., 1.)
        if actions.shape != (5, 7) or not np.isfinite(actions).all():
            raise ValueError("Decoy policy returned an invalid block")
        return dict(key=key, actions=actions.tolist(), total_ms=stats["total_ms"])

    def audit(self, source, first, second, prediction, target):
        if self.saved_pairs < self.args.audit_pairs:
            np.savez_compressed(self.folder/f"pair-{source:03d}.npz", source=first, target=second,
                                prediction=prediction, teacher=target)
            self.saved_pairs += 1

    def info(self, episode, branch):
        return dict(id=episode, group=self.group, branch=branch, task=self.sim.task, batch=self.batch,
                    instruction=self.sim.instruction, seed=self.seed, video_fps=self.sim.hz,
                    started_at=time.time(), horizon=self.sim.horizon, backend="MuJoCo · LIBERO",
                    mode="run", policy=self.args.policy if self.args.policy != "script" else "scripted_ground_truth",
                    camera_size=self.sim.size, fast_preview=self.args.preview,
                    renderer=os.environ.get("EMBODIED_RENDERER", "cpu"), tag=self.args.tag, trial=self.trial,
                    confirm_order=bool(self.args.confirm_order and (branch == "R" or self.args.monitor == "adaptive")),
                    keep_on_abstain=bool(self.args.keep_on_abstain and (branch == "R" or self.args.monitor == "adaptive")),
                    monitor=self.args.monitor, gate=self.args.gate,
                    fault=asdict(self.fault), decoy=self.decoy,
                    fork_at=self.args.fork_at, fork_on_alarm=self.args.fork_on_alarm,
                    calibration=self.predictor.meta["name"] if self.predictor else None,
                    calibration_id=self.predictor.meta["id"] if self.predictor else None,
                    in_calibration=bool(self.predictor and self.sim.layout=="standard"
                                        and self.seed in self.predictor.meta["seeds"]),
                    **self.sim.layout_fields,
                    models={k: v.info for k, v in self.models.items()})

    def run(self):
        start = "C" if self.forking else "live"
        self.branch(start)
        if self.fork:
            for branch in self.args.branches[1:]:
                if branch != "C":
                    self.branch(branch)
        by_branch = {v["branch"]: v for v in self.results}
        aa_match = None
        if "A" in by_branch:
            aa_match = by_branch["C"]["digest"] == by_branch["A"]["digest"]
        result = dict(group=self.group, task=self.sim.task, seed=self.seed, trial=self.trial, tag=self.args.tag,
                      fork_step=self.fork.obs["step"] if self.fork else None,
                      state=self.fork.sim.digest if self.fork else None, aa_match=aa_match,
                      branches=self.results)
        staged = self.folder/"report.partial"
        staged.write_text(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
        staged.replace(self.folder/"report.json")
        print("TRIAL", encode(result), flush=True)
        if aa_match is False:
            raise RuntimeError("A/A trajectories diverged. Invalid counterfactual experiment")
        return result

    def branch(self, branch):
        sim, args = self.sim, self.args
        fresh = self.fork is None
        episode = self.group if fresh else uid()
        meta = self.info(episode, branch)
        print("BEGIN", episode, branch, args.policy, args.tag, self.seed, flush=True)
        batch = deque(maxlen=16)
        prefix = []
        decoy = None
        scripted = args.policy == "script"
        if fresh:
            controller = Controller(self.models, args, sim.instruction, self.trial, sim.horizon, self.predictor)
            obs = sim.reset(self.seed, scripted=scripted)
            previous = dict(command=None, actuator_fault=None)
        else:
            self.fork.sim.restore()
            controller = self.fork.controller.clone()
            obs, previous = self.fork.obs, self.fork.previous
        resume = not fresh
        digest = hashlib.sha256()

        def waiting(call, review):
            # Publish the current views before a blocking request. This interim
            # packet is never recorded as a simulation step or model action.
            pending = {k:v for k,v in visible.items() if k not in ("front", "wrist")}
            pending.update(type="frame", episode=episode, group=self.group, branch=branch,
                           batch=self.batch, task=sim.task, seed=self.seed, instruction=sim.instruction,
                           timestamp=time.time(), recording=True, backend=meta["backend"], stale=False,
                           mode="run", horizon=sim.horizon, video_time=t/sim.hz, video_fps=sim.hz,
                           policy=meta["policy"], monitor=args.monitor, tag=args.tag, gate=args.gate,
                           controller="rua", pending_inference=call, sensor_fault=sensor_fault, **previous)
            pending["phase"] = ("正在倒序复核" if review else "正在选择工具") + f" · {call}/2"
            pending["signals"] = candidate.signals if candidate else controller.signals()
            self.feed.publish(pending,(visible["front"],visible["wrist"]))

        with Recording(meta, sim.size) as recording:
            if resume:
                for row, images in self.fork.prefix:
                    recording.write(dict(row, episode=episode, branch=branch, shared_prefix=True), images)
                    digest.update(row["signature"].encode())
            while True:
                t = obs["step"]
                # Only the controller's submitted action, robot state and observed RGB
                # are fed to models. Fault metadata stays on the recorder side.
                visible, sensor_fault = self.fault.sense(obs)
                inputs = {k: visible[k] for k in ("front", "wrist", "state", "step")}
                state_hash = fingerprint(sim)
                frame_hash = signature(visible, state_hash)
                digest.update(frame_hash.encode())
                if resume:
                    candidate, resume = self.fork.candidate, False
                else:
                    controller.advance(inputs, self.audit if args.audit_pairs and fresh else None)
                    candidate = None if scripted or obs["done"] else controller.candidate(inputs)
                enough_time = sim.horizon-t >= 20
                trigger = candidate is not None and candidate.suggestion != "C" and enough_time
                if self.fork is None and not obs["done"] and (
                        t == args.fork_at or (args.fork_on_alarm and trigger)):
                    self.fork = BranchPoint(Snapshot(sim), controller.clone(), obs, candidate, prefix, previous)
                    self.fork.archive(self.folder/"fork.npz")
                    print("FORK", self.group, t, state_hash, flush=True)
                at_fork = self.fork is not None and t == self.fork.obs["step"]
                info = {}
                if not obs["done"]:
                    if scripted:
                        action, stage = sim.scripted_action()
                        info.update(controller="scripted_ground_truth")
                    else:
                        choice = "C"
                        if at_fork and branch in ("R", "S"):
                            choice = branch
                        elif (not self.forking and args.monitor == "adaptive" and trigger and
                              not controller.intervention and self.budget_offer is None):
                            if self.allowance is not None:
                                self.budget_offer = self.allowance.offer(candidate.suggestion, t)
                            if self.budget_offer is None or self.budget_offer["accepted"]:
                                choice = candidate.suggestion
                        action, stage, info = controller.dispatch(inputs, candidate, choice, waiting=waiting)
                        if self.budget_offer and t == self.budget_offer["step"]:
                            info["budget_offer"] = self.budget_offer
                    if self.decoy and self.fault.active(t) and t % 5 == 0:
                        info["decoy"] = self.alternate_block(visible)
                        decoy = info["decoy"]["actions"]
                if controller.monitor is not None:
                    info.setdefault("signals", controller.signals())
                    if info["signals"].get("due") == t:
                        # Use the actual settlement frame for the overlay, even when
                        # the decision reads this score several observations later.
                        thumb = Image.fromarray(visible["front"]).resize((144, 144), Image.Resampling.BILINEAR)
                        info["pair_thumbnail"] = jpeg(np.asarray(thumb))
                if self.fork is not None:
                    meta.update(fork_step=self.fork.obs["step"], fork_hash=self.fork.sim.digest)
                batch.append(time.monotonic())
                fps = (len(batch)-1) / max(1e-6, batch[-1]-batch[0])
                row = {k: v for k, v in visible.items() if k not in ("front", "wrist")}
                row.update(type="frame", episode=episode, group=self.group, branch=branch, batch=self.batch,
                           task=sim.task, seed=self.seed, instruction=sim.instruction, timestamp=time.time(),
                           fps=round(fps, 2), recording=True, backend=meta["backend"], stale=False,
                           mode="run", horizon=sim.horizon, video_time=t/sim.hz, video_fps=sim.hz,
                           policy=meta["policy"], monitor=args.monitor, tag=args.tag, gate=args.gate,
                           sensor_fault=sensor_fault, signature=frame_hash, at_fork=at_fork,
                           fork_step=meta.get("fork_step"), **previous, **info)
                views = (visible["front"], visible["wrist"])
                recording.write(row, views)
                self.feed.publish(row, views)
                if self.forking and self.fork is None:
                    prefix.append((row, views))
                if obs["done"]:
                    break
                applied, fault = self.fault.actuate(t, action, decoy[t % 5] if decoy else None)
                previous = dict(command=np.asarray(action).tolist(), actuator_fault=fault)
                obs = sim.step_external(applied, stage)
            controller.save_features(recording.folder)
            meta.update(controller.metadata(), digest=digest.hexdigest())
            if self.allowance is not None:
                choice = (controller.intervention or {}).get("choice")
                meta["budget"] = self.allowance.settle(self.budget_offer, choice, controller.calls)
        self.results.append(dict(id=episode, branch=branch, steps=t, success=obs["success"],
                                 digest=digest.hexdigest(), **controller.metadata()))
        print("END", episode, branch, t, obs["success"], flush=True)
