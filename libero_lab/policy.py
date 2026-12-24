"""One causal controller per branch, with an immutable decision point shared across forks."""
from collections import deque
from copy import deepcopy
from dataclasses import dataclass
import time

import numpy as np

from libero_lab.control import (array_hash, choose_block, execute_tool, overlap, phase, rounded, reversed_options,
                     sampling_key, select_tool, tool_options)
from libero_lab.monitor import Monitor, STRIDE


@dataclass
class Candidate:
    actions: np.ndarray
    probes: dict
    key: int
    stage: str
    signals: dict
    correction: np.ndarray
    suggestion: str
    reasons: list
    timing: dict


class Controller:
    def __init__(self, models, args, instruction, trial, horizon, predictor):
        self.models = models
        self.name, self.mode = args.policy, args.monitor
        self.confirm_order = getattr(args, "confirm_order", False)
        self.keep_on_abstain = getattr(args, "keep_on_abstain", False)
        self.instruction, self.trial, self.horizon = instruction, trial, horizon
        self.monitor = Monitor(predictor, args.gate) if self.mode != "off" else None
        self.queue = deque()
        self.history = deque(maxlen=3)
        self.prev = self.tool = None
        self.recovery = None
        self.tool_end, self.calls, self.rua_steps, self.samples = 0, 0, 0, 0
        self.intervention = None
        self.interrupted = None
        self.first_alarm = None
        self.events, self.features = [], []
        self.last_signals = {}
        self.stage = "准备就绪"
        self.handback = False
        self.latency = {name: [] for name in models}

    def clone(self):
        return deepcopy(self, {id(self.models): self.models})

    def sample(self, obs, draw):
        key = sampling_key(self.trial, obs["step"], draw)
        images = {k: obs[k] for k in ("front", "wrist")}
        meta, result = self.models[self.name].request(
            dict(images, state=np.asarray(obs["state"])), timeout=300 if self.samples == 0 else 60,
            prompt=self.instruction, key=key, readout=True)
        self.latency[self.name].append(meta["total_ms"])
        self.samples += 1
        actions = result.pop("actions")
        if actions.shape != (10, 7) or not np.isfinite(actions).all():
            raise ValueError("Policy returned invalid actions")
        return key, np.clip(actions, -1., 1.), result, dict(meta, clipped=int(np.sum(np.abs(actions) > 1)))

    def advance(self, obs, audit):
        if self.monitor is None:
            return
        t = obs["step"]
        self.monitor.advance(t, obs["front"], self.models["teacher"], audit)
        if self.monitor.last and self.monitor.last["due"] == t:
            self.latency["teacher"].append(self.monitor.last["teacher_total_ms"])

    def candidate(self, obs):
        """Use the same prepared candidate for continue, resample and intervention."""
        if self.queue or self.recovery is not None:
            return None
        if obs["step"] % STRIDE:
            raise RuntimeError("Policy boundary drift")
        key, actions, probes, timing = self.sample(obs, 4 if self.handback else 0)
        self.handback = False
        disagreement = overlap(actions, self.prev)
        signals, correction = {"overlap": disagreement}, np.zeros(3)
        suggestion, reasons = "C", []
        if self.monitor is not None:
            signals, correction = self.monitor.observe(probes["z"], probes["q"], obs["state"], disagreement)
            suggestion, reasons = self.monitor.recommend(signals)
            if suggestion != "C" and self.first_alarm is None:
                self.first_alarm = obs["step"]
        return Candidate(actions, probes, key, phase(obs["state"], actions), signals, correction,
                         suggestion, reasons, timing)

    def metadata(self):
        return dict(policy_calls=self.samples, rua_calls=self.calls, rua_steps=self.rua_steps,
                    intervention=self.intervention, first_alarm=self.first_alarm, events=self.events,
                    latency={k: dict(n=len(v), total_ms=round(sum(v), 2), p50_ms=round(float(np.median(v)), 2),
                                     p95_ms=round(float(np.percentile(v, 95)), 2)) for k, v in self.latency.items() if v})

    def log(self, t, kind, **values):
        self.events.append(dict(step=t, kind=kind, **values))

    def invalidate(self):
        self.prev = None
        self.queue.clear()
        self.last_signals = {}
        return self.monitor.invalidate() if self.monitor is not None else 0

    def issue(self, obs, block, candidate, info):
        if self.queue:
            raise RuntimeError("Will not overwrite an unexecuted command")
        t = obs["step"]
        self.prev, self.stage = block, phase(obs["state"], block)
        self.queue.extend(block[:STRIDE])
        self.history.append(dict(t=t, state=rounded(obs["state"]), command=rounded(block[:STRIDE])))
        if self.monitor is not None:
            self.monitor.issue(obs["front"], candidate.probes["prediction"], obs["state"], block)
            info.update(forecast_due=t+31, segment=self.monitor.segment)
        self.features.append(dict(t=t, z=candidate.probes["z"], q=candidate.probes.get("q", np.empty(0)),
                                  state=obs["state"], actions=block,
                                  segment=self.monitor.segment if self.monitor else 0))
        info.update(block_hash=array_hash(block), block=rounded(block))

    def begin(self, obs, candidate, choice):
        t = obs["step"]
        info = dict(decision=choice, proposal=candidate.suggestion, reasons=candidate.reasons,
                    proposal_hash=array_hash(candidate.actions), key=candidate.key,
                    signals=candidate.signals, timing=candidate.timing)
        self.last_signals = candidate.signals
        self.stage = candidate.stage
        block = candidate.actions
        if choice in ("R", "S"):
            if self.intervention is not None:
                raise RuntimeError("At most one intervention per rollout")
            self.intervention = dict(step=t, choice=choice)
            # Retain the original proposal, including a deferred R request that
            # might later issue this same block if the tool declines to act.
            self.interrupted = dict(t=t, z=candidate.probes["z"], q=candidate.probes.get("q", np.empty(0)),
                                    state=obs["state"], actions=candidate.actions, correction=candidate.correction)
            self.log(t, choice, reasons=candidate.reasons)
        if choice == "S":
            alternatives = [self.sample(obs, i) for i in (1, 2, 3)]
            blocks = [candidate.actions, *(v[1] for v in alternatives)]
            idx, distances = choose_block(blocks, self.prev)
            block = blocks[idx]
            info["resample"] = dict(selected=idx, distances=distances, keys=[candidate.key, *(v[0] for v in alternatives)],
                                    hashes=[array_hash(b) for b in blocks],
                                    extra_ms=round(sum(v[3]["total_ms"] for v in alternatives), 2))
            info["discarded"] = self.invalidate()
            if self.monitor is not None:
                self.monitor.observe(candidate.probes["z"], candidate.probes["q"], obs["state"], None)
        elif choice == "R":
            # Keep both the monitor's outstanding forecasts and the observation
            # context intact until we know there will be a physical intervention.
            if not self.keep_on_abstain:
                info["discarded"] = self.invalidate()
            evidence = {k: round(float(candidate.signals[k]), 6) for k in
                        ("e31", "p90", "e5", "motion", "grip", "overlap") if candidate.signals.get(k) is not None}
            evidence["unusual"] = candidate.reasons
            last_grip = self.history[-1]["command"][-1][-1] if self.history else -1.
            self.recovery = dict(evidence=evidence, correction=candidate.correction, start=t,
                                 grip=last_grip, previous=None)
            return info
        elif choice != "C":
            raise ValueError(choice)
        self.issue(obs, block, candidate, info)
        return info

    def ask(self, obs, info, choices, evidence, remaining, calls_left):
        if self.calls >= 2:
            raise RuntimeError("RUA call allowance exhausted")
        self.calls += 1
        before = time.monotonic()
        try:
            tool, response = select_tool(self.models["rua"], choices, obs, self.instruction,
                                         list(self.history), self.stage, evidence, remaining,
                                         calls_left, self.recovery["previous"])
            if time.monotonic()-before > 10:
                raise TimeoutError("RUA response arrived too late")
            return tool,response
        except (TimeoutError, EOFError, OSError, RuntimeError, ValueError, KeyError) as exc:
            info["rua_error"] = type(exc).__name__
            self.log(obs["step"], "tool_error", error=type(exc).__name__)
            print("RUA unavailable", repr(exc), flush=True)
            return None,None
        finally:
            self.latency["rua"].append(round(1000*(time.monotonic()-before), 2))

    def get_tool(self, obs, info, waiting=None):
        t, recovery = obs["step"], self.recovery
        remaining = min(40 - self.rua_steps, self.horizon-t)
        if self.calls >= 2 or remaining < 10 or (self.confirm_order and self.calls):
            return None
        choices = tool_options(obs["state"], recovery["grip"], recovery["correction"],
                               remaining, recovery["previous"], self.history)
        if len(choices) <= 1:
            return None
        evidence = dict(recovery["evidence"],
                        finger_gap_mm=round(abs(obs["state"][6]-obs["state"][7])*1000, 2),
                        last_gripper_request="close" if recovery["grip"] > 0 else "open")
        available = 2-self.calls
        if waiting:
            waiting(self.calls+1, False)
        tool, response = self.ask(obs,info,choices,evidence,remaining,available)
        if tool is None:
            return None
        info["rua"] = response
        if self.confirm_order and tool["tool"] != "handback":
            # Both requests describe the exact same unexecuted decision. Only
            # the tool permutation changes. Charge both, even on disagreement.
            if waiting:
                waiting(self.calls+1, True)
            other,review = self.ask(obs,info,reversed_options(choices),evidence,remaining,available)
            if other is None:
                return None
            info["order_check"] = review
            info["order_conflict"] = other["tool"] != tool["tool"]
            self.log(t, "order_check", first=tool["tool"], second=other["tool"])
            if info["order_conflict"]:
                return None
        self.log(t, "tool", tool=tool["tool"])
        if tool["tool"] == "handback":
            return None
        self.tool_end = t + tool["steps"]
        recovery.update(previous=tool["tool"], grip=tool["grip"])
        if tool["tool"] == "move":
            recovery["correction"] = np.zeros(3)
        self.history.append(dict(t=t, state=rounded(obs["state"]), tool=tool))
        return tool

    def dispatch(self, obs, candidate, choice="C", *, waiting=None):
        t = obs["step"]
        info = self.begin(obs, candidate, choice) if candidate is not None else {}
        if self.recovery is not None:
            if self.tool is None or t >= self.tool_end:
                self.tool = self.get_tool(obs, info, waiting)
            if self.tool is not None:
                if self.keep_on_abstain and self.rua_steps == 0:
                    info["discarded"] = self.invalidate()
                self.rua_steps += 1
                info.update(controller="rua", tool=self.tool, rua_steps=self.rua_steps)
                return execute_tool(self.tool, obs["state"]), "RUA · "+self.tool["tool"], info
            self.log(t, "handback", steps=self.rua_steps)
            self.recovery = None
            info["handback"] = True
            if self.keep_on_abstain and self.rua_steps == 0 and candidate is not None:
                self.issue(obs, candidate.actions, candidate, info)
                info["kept_candidate"] = True
                self.log(t, "kept_candidate")
            else:
                self.invalidate()
                self.handback = True
                fresh = self.candidate(obs)
                next_info = self.begin(obs, fresh, "C")
                # Keep the original trigger if handback occurred on the same frame.
                info.update(fresh_key=fresh.key, fresh_hash=next_info["block_hash"])
                if candidate is None:
                    info.update(next_info)
                else:
                    info["fresh"] = next_info
                    if "forecast_due" in next_info:
                        info.update(forecast_due=next_info["forecast_due"], segment=next_info["segment"])
        if not self.queue:
            raise RuntimeError("Missing command")
        info["controller"] = self.name
        return self.queue.popleft(), self.stage, info

    def signals(self):
        if self.monitor is None:
            return {}
        # Keep short telemetry until the next decision. Always expire old pair scores.
        out = {k: v for k, v in self.last_signals.items() if k in ("e5", "motion", "grip", "overlap", "streak")}
        return dict(out, **self.monitor.signals())

    def save_features(self, folder):
        if self.interrupted is not None:
            np.savez_compressed(folder/"intervention.npz", **self.interrupted)
        if self.features:
            np.savez_compressed(folder/"features.npz", **{k: np.stack([x[k] for x in self.features])
                                                         for k in self.features[0]})
