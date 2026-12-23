"""Causal feature prediction, delayed V-JEPA pair scoring, and one-shot routing."""
from collections import deque
import base64
import json
import time

import numpy as np


LONG = 31
STRIDE = 5


def normalized(x):
    return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-6)


def pair_score(prediction, target, spatial=False):
    if prediction.shape != (576, 1408) or prediction.shape != target.shape:
        raise ValueError("Prediction and target must match the ViT-g 24x24 patch grid")
    a, b = normalized(prediction.astype(np.float32)), normalized(target.astype(np.float32))
    errors = np.clip(1 - np.sum(a*b, axis=-1), 0, 2)
    if not np.isfinite(errors).all():
        raise ValueError("Non-finite JEPA residual")
    result = {"e31": float(errors.mean()), "p90": float(np.quantile(errors, .90))}
    if spatial:
        # For display only. The router uses the unquantized mean and percentile.
        quantized = np.round(errors * 127.5).astype(np.uint8)
        result["patches"] = base64.b64encode(quantized.tobytes()).decode("ascii")
    return result


def robot(state):
    return np.asarray([*state[:3], abs(state[6]-state[7])], dtype=np.float64)


def feature(z, q):
    return np.concatenate([normalized(np.asarray(x, dtype=np.float64)) for x in (z, q)], axis=-1)


class Predictor:
    """A small frozen action-conditioned predictor trained only on successful nominal runs."""
    def __init__(self, arrays):
        self.arrays = arrays
        self.meta = json.loads(str(arrays["metadata"])) if "metadata" in arrays else {}

    @classmethod
    def load(cls, file):
        with np.load(file, allow_pickle=False) as data:
            return cls({k: data[k] for k in data.files})

    def project(self, z, q):
        a = self.arrays
        return ((feature(z, q) - a["center"]) @ a["basis"]) / a["scale"]

    @staticmethod
    def features(recent, current, actions):
        # Three decision boundaries of context, padded on the left at the start.
        points = ([recent[0]]*2 + list(recent))[-3:]
        return np.concatenate([points[-1], points[-1]-points[-2], points[-2]-points[-3],
                               current, np.asarray(actions[:STRIDE]).reshape(-1)])

    def predict(self, recent, current, actions):
        a = self.arrays
        x = self.features(recent, current, actions)
        residual = ((x - a["x_mean"]) / a["x_std"]) @ a["weights"] + a["y_mean"]
        return np.concatenate([recent[-1], current]) + residual

    @staticmethod
    def measure(expected, latent, current):
        delta = expected - np.concatenate([latent, current])
        return dict(e5=float(np.sqrt(np.mean(delta[:-4]**2))),
                    motion=float(np.linalg.norm(delta[-4:-1])), grip=float(abs(delta[-1]))), delta[-4:-1]


class Monitor:
    """A monitor never receives future observations, injected actions, or fault labels."""
    def __init__(self, predictor=None, gate="hybrid"):
        self.model = predictor
        self.gate = gate
        self.segment = 0
        self.pairs = deque()
        self.last = None
        self.short = None
        self.latents = deque(maxlen=3)
        self.streak = 0
        self.prev_alarms = set()
        self.step = -1

    def invalidate(self):
        n = len(self.pairs)
        self.segment += 1
        self.pairs.clear()
        self.last = self.short = None
        self.latents.clear()
        self.prev_alarms.clear()
        self.streak = 0
        return n

    def advance(self, t, front, teacher, audit=None):
        if t != self.step+1:
            raise ValueError("Monitor requires contiguous control observations")
        self.step = t
        if self.last and t - self.last["due"] >= STRIDE:
            self.last = None
        if not self.pairs or self.pairs[0][0] + LONG > t:
            return
        source, segment, rgb, prediction, issued = self.pairs.popleft()
        if source + LONG != t or segment != self.segment:
            raise RuntimeError("Stale JEPA prediction")
        collected = time.time()
        stats, value = teacher.request({"source": rgb, "target": front})
        residual = pair_score(prediction, value["target"], spatial=True)
        self.last = dict(residual, issued=source, due=t, segment=segment, issued_at=issued,
                         collected_at=collected, scored_at=time.time(), teacher_ms=stats["infer_ms"],
                         teacher_total_ms=stats["total_ms"])
        if audit is not None:
            audit(source, rgb, front, prediction, value["target"])

    def observe(self, z, q, state, overlap):
        """Settle short forecast at a policy boundary before considering any intervention."""
        result, correction = self.signals(), np.zeros(3)
        result["overlap"] = overlap
        if self.model is not None:
            latent = self.model.project(z, q)
            if self.short is not None:
                src, expected, issued = self.short
                if self.step != src + STRIDE:
                    raise RuntimeError("Stale short forecast")
                scores, correction = self.model.measure(expected, latent, robot(state))
                result.update(scores, source5=src, due5=self.step, issued5_at=issued, scored5_at=time.time())
                self.short = None
            self.latents.append(latent)
        return result, correction

    def issue(self, front, prediction, state, actions):
        if self.step < 0 or self.step % STRIDE:
            raise ValueError("Only issue forecasts at policy boundaries")
        if self.pairs and self.pairs[-1][0] == self.step:
            raise ValueError("Only one long forecast per boundary")
        if self.model is not None:
            if self.short is not None or not self.latents:
                raise RuntimeError("Missing or overlapping short forecast")
            self.short = (self.step, self.model.predict(list(self.latents), robot(state), actions), time.time())
        self.pairs.append((self.step, self.segment, front, prediction, time.time()))
        if len(self.pairs) > 7:
            raise RuntimeError("JEPA queue exceeded 31-step horizon")

    def signals(self):
        result = dict(segment=self.segment, pending=len(self.pairs))
        if self.last:
            result.update(self.last)
        if self.model:
            result["limits"] = self.model.meta["limits"]
        return result

    def recommend(self, signals):
        if self.model is None:
            return "C", []
        available = {"hybrid": ("e31", "p90", "e5", "motion", "grip"),
                     "jepa": ("e31", "p90"), "short": ("e5",),
                     "motion": ("motion", "grip")}[self.gate]
        limits = self.model.meta["limits"]
        ratios = {k: signals[k] / limits[k] for k in available if k in signals}
        alarms = {k for k, v in ratios.items() if v > 1.}
        repeated = bool(alarms & self.prev_alarms)
        self.prev_alarms = alarms
        self.streak = self.streak + 1 if alarms else 0
        signals.update(ratios=ratios, streak=self.streak, decided_at=time.time())
        semantic = bool(alarms & {"e31", "p90"})
        short = "e5" in alarms
        physical = bool(alarms & {"motion", "grip"})
        severe = max(ratios.values(), default=0.) >= 1.65
        # A deliberately conservative cold start. Not a trained branch-benefit estimator.
        if severe or repeated or (semantic + short + physical >= 2):
            return "R", sorted(alarms)
        if semantic and max(ratios.values()) >= 1.10:
            return "S", sorted(alarms)
        return "C", sorted(alarms)
