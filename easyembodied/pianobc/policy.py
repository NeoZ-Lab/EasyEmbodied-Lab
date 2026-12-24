"""Portable NumPy inference for small students. ACT delegates execution to LeRobot."""
from __future__ import annotations

from collections import deque
from pathlib import Path

import numpy as np

from ..config import require
from ..data import COLUMNS, FIRST_ONSET, KEYS, state
from ..piano import Keys
from .collection import KINDS
from .prepare import checksum, read

HISTORY = 8
CHUNK = 4
CONSUME = 2
WIDTH = 64
OBS_STATE = "observation.state"
OBS_ENV = "observation.environment_state"


def features(x, kind):
    """An invertible score clock. No future note after the public one-step preview."""
    x = np.asarray(x, dtype=np.float32)
    require(x.shape[-1] == len(COLUMNS) and kind in KINDS, "Invalid observation or policy")
    z = x[..., :12 if kind == "score_gru" else 32].copy()
    z[..., 0] = x[..., 1]
    z[..., 1] = x[..., 0] - x[..., 1]
    return z


def sigmoid(x):
    return 1 / (1 + np.exp(-np.clip(x, -80, 80)))


def _shapes(kind):
    if kind == "mlp":
        return {"0.weight": (WIDTH, 32), "0.bias": (WIDTH,),
                "2.weight": (WIDTH, WIDTH), "2.bias": (WIDTH,),
                "4.weight": (5, WIDTH), "4.bias": (5,)}
    return {"gru.weight_ih_l0": (3 * WIDTH, 12 if kind == "score_gru" else 32),
            "gru.weight_hh_l0": (3 * WIDTH, WIDTH),
            "gru.bias_ih_l0": (3 * WIDTH,), "gru.bias_hh_l0": (3 * WIDTH,),
            "head.weight": (5, WIDTH), "head.bias": (5,)}


def native_input(x):
    """The score is environment state. The remaining 20 columns are robot feedback."""
    return {OBS_STATE: x[..., 12:], OBS_ENV: x[..., :12]}


class Policy:
    """Call reset at every episode boundary. The first 31 commands are released keys."""

    def __init__(self, directory, *, mute=False):
        folder = Path(directory)
        spec = read(folder / "policy.json")
        self.sha256 = checksum(folder / "policy.json")
        self.kind = kind = spec["kind"]
        self.threshold = float(spec["threshold"])
        self.mute = mute
        self.mean, self.scale = (np.asarray(spec[k], dtype=np.float32) for k in ("mean", "scale"))
        require(spec["version"] == 1 and spec["columns"] == COLUMNS and spec["keys"] == list(KEYS)
                and kind in KINDS and spec["hz"] == 25 and 0 < self.threshold < 1
                and np.isfinite(self.mean).all() and np.isfinite(self.scale).all()
                and (self.scale > 0).all() and self.mean.shape == self.scale.shape
                == (12 if kind == "score_gru" else 32,), "Incompatible G1 policy")
        items = {"model.safetensors", "config.json"} if kind == "chunk" else {"weights.npz"}
        require(set(spec["files"]) == items and all(
            checksum(folder / k) == spec["files"][k] for k in items), "Changed policy weights")
        if kind == "chunk":
            from lerobot.policies.act.modeling_act import ACTPolicy
            self.net = ACTPolicy.from_pretrained(folder, local_files_only=True)
            self.net.to("cpu").eval()
            require(self.net.config.chunk_size == CHUNK and self.net.config.n_action_steps == CONSUME,
                    "Incompatible action chunk")
        else:
            with np.load(folder / "weights.npz", allow_pickle=False) as arrays:
                self.w = dict(arrays)
            require({k: a.shape for k, a in self.w.items()} == _shapes(kind)
                    and all(a.dtype == np.float32 and np.isfinite(a).all() for a in self.w.values()),
                    "Malformed parameters")
        self.reset()

    def reset(self):
        self._history = deque(maxlen=HISTORY)
        self._tick = None
        self.last_scores = None
        self.last_source = None
        self._calls = 0
        if self.kind == "chunk":
            self.net.reset()

    def _linear(self, x, name):
        return self.w[name + ".weight"] @ x + self.w[name + ".bias"]

    def _forward(self, x):
        if self.kind == "mlp":
            a = np.tanh(self._linear(x, "0"))
            return self._linear(np.tanh(self._linear(a, "2")), "4")
        if self.kind == "chunk":
            import torch
            self.last_source = "act" if self._calls % CONSUME == 0 else "queue"
            self._calls += 1
            return self.net.select_action(native_input(torch.from_numpy(x[None])))[0].numpy()
        # PyTorch gate order r, z, n. Rebuild the hidden state across this episode's
        # last eight valid frames only, exactly as in the finite-window trainer.
        w = self.w
        self._history.append(w["gru.weight_ih_l0"] @ x + w["gru.bias_ih_l0"])
        h = np.zeros(WIDTH, dtype=np.float32)
        for a in self._history:
            b = w["gru.weight_hh_l0"] @ h + w["gru.bias_hh_l0"]
            rz = sigmoid(a[:2 * WIDTH] + b[:2 * WIDTH])
            r, z = rz[:WIDTH], rz[WIDTH:]
            n = np.tanh(a[2 * WIDTH:] + r * b[2 * WIDTH:])
            h = n + z * (h - n)
        return self._linear(h, "head")

    def choose(self, obs):
        row = vars(obs) if isinstance(obs, Keys) else obs
        tick = row["tick"]
        require(type(tick) is int and (tick == self._tick + 1 if self._tick is not None
                                       else tick in (0, FIRST_ONSET - 1)), "Reset at episode start")
        x = features(state(row), self.kind)
        self._tick = tick
        if tick < FIRST_ONSET - 1:
            self.last_source = "warmup"
            return (0,) * 5
        x = np.clip((x - self.mean) / self.scale, -8, 8)
        if self.mute:
            # Only the physical feedback is removed. Previous requests remain known.
            x[12:27] = 0.
        self.last_source = self.kind
        self.last_scores = sigmoid(self._forward(x))
        require(np.isfinite(self.last_scores).all(), "Nonfinite output")
        return tuple(map(int, self.last_scores >= self.threshold))
