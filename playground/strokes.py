"""A drawer-trained, single-retry gate on held-out mechanisms and layouts.

At run time the gate sees only a touch bit and a calibrated visual stroke.
The same interlock forbids a repeat against fixed hardware for every policy.
"""
from __future__ import annotations

from collections import deque
from functools import lru_cache
import json

import numpy as np

from .arm import Manipulate, LABELS, TARGETS
from .common import ASSETS, metric

FILE = ASSETS/"strokes.json"
POLICIES = ("contact", "repeat", "engineering", "relative", "stroke")
TRIALS = ("drawer", "door", "switch")
TITLES = dict(contact="碰到就交还", repeat="总是再做", engineering="按要求行程",
              relative="按全程迁移", stroke="按目标迁移", accept="直接交还")


@lru_cache(maxsize=1)
def coefficients():
    return json.loads(FILE.read_text())["coefficients"]


def ratio(evidence, scale):
    return round(evidence["visual"]/scale, 6) if evidence["seen"] else -1.


def decide(policy, observation, thresholds=None):
    """No simulator position, seed, or reference label is passed here."""
    if policy == "accept": return False
    if policy == "repeat": return True
    if policy == "contact": return not observation["seen"]
    if policy == "engineering": return observation["target_ratio"] < 1.
    if policy not in ("relative", "stroke"): raise ValueError(policy)
    if thresholds is None: thresholds = coefficients()
    feature = "target_ratio" if policy == "stroke" else "range_ratio"
    return observation[feature] < thresholds[policy]


class StrokeTrial(Manipulate):
    """One mechanism in a rearranged scene. Exactly one decision between strokes."""
    def __init__(self, seed, key, gate):
        if (type(seed) is not int or not 0 <= seed <= 9999 or key not in TRIALS
                or gate not in POLICIES+("accept",)): raise ValueError("invalid mechanism test")
        super().__init__("arm", seed, "auto", "layout")
        self.part, self.gate = key, gate
        self.title = LABELS[key]+" · 行程迁移"
        self.goal, self.steps = [key], [LABELS[key], "复查"]
        self.pending = deque([key, "verify"])
        self.imposed_value = round(float(self.rng.uniform(0., .016 if key == "switch" else 4.)), 7)
        self.starting = {j:self.q(j) for j in self.controlled if j != key}
        self.max_drift = 0.
        self.deciding = False
        self.repeated = False
        self.interlock = False
        self.observation = None
        self.full_stroke = float(self.m.joint(key).range[1])
        self.logs.clear()
        self.log("机构换位", "首次下降有高度偏差" if key == "switch" else "首次撤手时滑轨受到短暂反力", "system")
        self.strategy(TITLES[gate], "同一新布局，最多允许一次补做。固定障碍接触保护始终启用。")

    def next_phase(self):
        if self.deciding:
            self.deciding = False
            self.repeated = not self.interlock and decide(self.gate, self.observation)
            self.pending = deque(([self.part] if self.repeated else [])+["verify"])
            note = "固定障碍，停止施力" if self.interlock else ("补做一次" if self.repeated else "交还复查")
            obs = self.observation
            self.log(note, f"{TITLES[self.gate]} · 观测 {1000*obs['visual']:.2f} mm，"
                     f"目标 {1000*TARGETS[self.part]:.0f} mm", "alert" if self.repeated else "agent")
        super().next_phase()
        if self.current == "switch" and self.attempts["switch"] == 1:
            # A vertical approach error, never a direct edit of the slider.
            self.remaining[-2][0][2] += self.imposed_value
            self.log("首按偏浅", f"指尖下降量减少 {1000*self.imposed_value:.2f} mm", "alert")

    def forces(self):
        super().forces()
        key = self.part
        if (key != "switch" and self.current == key and self.attempts[key] == 1
                and len(self.remaining) == 1 and 10 <= self.remaining[0][6] <= 13):
            if self.remaining[0][6] == 10:
                self.log("滑轨反力", f"{self.imposed_value:.2f} N，持续 160 ms", "alert")
            self.d.qfrc_applied[self.m.joint(key).dofadr[0]] -= self.imposed_value

    def evidence(self):
        super().evidence()
        # Always measure on contact. In particular there is no position-based
        # subsampling of the peak used by this experiment.
        if self.current == "switch" and self.m.body("button_body").id in self.contacts:
            self.measure_part("switch")
        for key, start in self.starting.items():
            self.max_drift = max(self.max_drift, abs(self.q(key)-start))

    def finish_phase(self):
        if self.current == "verify":
            # Score the final state. The normal multi-step recovery loop would
            # otherwise perform a second decision using privileged truth.
            previous = self.mode
            try:
                self.mode = "direct"
                super().finish_phase()
            finally:
                self.mode = previous
            return
        super().finish_phase()
        self.pending = deque(["verify"])
        if len(self.stroke_samples) == 1:
            item = self.stroke_samples[0]
            self.observation = dict(seen=item["seen"], visual=item["visual"],
                                    range_ratio=ratio(item, self.full_stroke),
                                    target_ratio=ratio(item, TARGETS[self.part]))
            self.interlock = self.part in self.blocked
            self.deciding = True

    def state(self):
        v = super().state()
        q = self.maxpress if self.part == "switch" else self.q(self.part)
        target = TARGETS[self.part]
        measured = self.observation["visual"] if self.observation else None
        v["metrics"] = [
            metric("峰值" if self.part == "switch" else "行程", f"{q*1000:.1f}", "mm", q/target),
            metric("目标", f"{target*1000:.0f}", "mm"),
            metric("首次观测", "—" if measured is None else f"{measured*1000:.1f}", "mm"),
            metric("补做", int(self.repeated), "次")]
        return v
