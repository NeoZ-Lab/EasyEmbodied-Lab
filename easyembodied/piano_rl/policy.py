"""Portable actor. No simulator, reward, intervention schedule or SB3 runtime access."""
from __future__ import annotations

from pathlib import Path

import numpy as np

from ..config import require
from ..piano import Keys
from ..pianobc.policy import Policy as Student
from ..pianobc.prepare import checksum, read
from ..records import digest

FEATURES = ["edge_this_slot", "age", "period", "key_position", "key_speed",
            "repeat_next", "base_confidence"]
ACTIONS = ["keep", "release"]
SHAPES = [(16, len(FEATURES)), (16,), (16, 16), (16,), (2, 16), (2,)]


class Actor:
    """Only the trained categorical actor is needed for deterministic deployment."""

    def __init__(self, path, base):
        record = read(path)
        signature = record.pop("sha256")
        require(digest(record) == signature and record["version"] == 1
                and record["base"] == base and record["features"] == FEATURES
                and record["actions"] == ACTIONS, "Wrong PPO parent or actor record")
        self.weights = [np.asarray(w, dtype=np.float32) for w in record["weights"]]
        require([x.shape for x in self.weights] == SHAPES
                and all(np.isfinite(x).all() for x in self.weights), "Malformed PPO weights")
        self.sha256 = checksum(path)
        self.seed = record["seed"]

    def predict(self, x):
        w, b, v, c, head, bias = self.weights
        hidden = np.tanh(v @ np.tanh(w @ x + b) + c)
        logits = head @ hidden + bias
        probs = np.exp(logits - logits.max())
        return int(np.argmax(logits)), float(probs[1] / probs.sum())


class Gate(Student):
    """Run the frozen skill at 25 Hz. Offer one binary intervention per eligible slot."""

    def __init__(self, base_dir, *, mute=False):
        super().__init__(base_dir, mute=mute)
        require(self.kind == "gru" and read(Path(base_dir) / "policy.json")["seed"] == 17,
                "Use the frozen GRU-17 student")
        self.base_hash = self.sha256

    def reset(self):
        super().reset()
        self.proposal = self.pending = self.last_gate = None
        self.down = (False,) * 5
        self.seen = self.asked = self.release = False

    def offer(self, obs):
        require(self.pending is None, "Previous intervention is unresolved")
        proposal = self.proposal = super().choose(obs)
        row = vars(obs) if isinstance(obs, Keys) else obs
        self.last_gate = None
        j, phase = row["current"], row["phase"]
        before = self.down
        self.down = tuple(a > .018 if down else a >= .036
                          for a, down in zip(row["angle_rad"], before, strict=True))
        if phase == 0:
            self.seen = self.asked = self.release = False
        if j is None or not phase:
            return None
        self.seen |= self.down[j] and not before[j]
        if self.asked or not row["previous"][j] or self.down[j] or not proposal[j]:
            return None
        self.pending = dict(key=j, phase=phase, tick=row["tick"] + 1, seen=self.seen)
        # Fixed units. No estimates from another episode or data split.
        x = [1. if self.seen else -1., (phase - 2.) / 2, (row["step"] - 8.) / 4,
             row["angle_rad"][j] / .04, row["speed_rad_s"][j] / 2,
             float(row["next_key"] == j), 2 * self.last_scores[j] - 1.]
        return np.clip(np.asarray(x, dtype=np.float32), -2, 2)

    def finish(self, obs, action=None, probability=None):
        if self.pending is not None:
            require(type(action) is int and action in (0, 1), "Expected binary PPO decision")
            self.asked, self.release = True, bool(action)
            self.last_gate = dict(self.pending, action=ACTIONS[action], release_probability=probability)
            self.pending = None
            self.last_source = "ppo_" + ACTIONS[action]
        else:
            require(action is None, "No intervention opportunity")
        if self.release:
            j = obs.current if isinstance(obs, Keys) else obs["current"]
            if j is not None and self.proposal[j]:
                self.last_source = "ppo_release"
                return tuple(0 if i == j else k for i, k in enumerate(self.proposal))
        return self.proposal


class Policy(Gate):
    """Wrap a selected GRU directory with one checksum-bound actor JSON file."""

    def __init__(self, gru_dir, ppo_path, *, mute=False):
        super().__init__(gru_dir, mute=mute)
        self.actor = Actor(ppo_path, self.base_hash)
        self.sha256 = self.actor.sha256

    def choose(self, obs):
        x = self.offer(obs)
        return self.finish(obs) if x is None else self.finish(obs, *self.actor.predict(x))
