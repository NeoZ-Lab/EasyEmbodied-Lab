"""Two interchangeable high-level drivers for the same 50 Hz Go2 policy.

The sensor rig has a compass-stabilised odometer, labelled range/bearing
landmarks and a top-down two-channel image of painted navigation beacons.
Neither learned weights nor an absolute robot position are given to players.
"""
from __future__ import annotations

from functools import lru_cache
import math

import numpy as np

from easyembodied.games.courses import RATE


class LandmarkSLAM:
    """Planar EKF-SLAM with measured heading, unknown landmark locations and known IDs."""

    def __init__(self, start):
        self.mean = np.array([start, 0.])
        self.cov = np.eye(2) * 1e-6
        self.ids = {}

    def predict(self, velocity):
        self.mean[:2] += velocity / RATE
        self.cov[:2, :2] += np.eye(2) * .00065**2

    def observe(self, key, distance, bearing):
        measurement = np.array([math.cos(bearing), math.sin(bearing)]) * distance
        noise = np.eye(2) * .006**2
        if key not in self.ids:
            n = len(self.mean)
            self.ids[key] = n
            self.mean = np.append(self.mean, self.mean[:2] + measurement)
            self.cov = np.block([[self.cov, self.cov[:, :2]],
                                 [self.cov[:2, :], self.cov[:2, :2] + noise]])
            return
        j = self.ids[key]
        # H has just two non-zero blocks: -I for the robot and +I for this marker.
        delta = measurement - (self.mean[j:j+2] - self.mean[:2])
        cross = self.cov[:, j:j+2] - self.cov[:, :2]
        innovation = cross[j:j+2] - cross[:2] + noise
        gain = np.linalg.solve(innovation, cross.T).T
        self.mean += gain @ delta
        self.cov -= gain @ cross.T


class Sensors:
    def __init__(self, length, start):
        self.map = LandmarkSLAM(start)
        self.markers = [(2*i, (-1)**i * 1.42) for i in range(int(length / 2) + 1)]
        self.tick = 0

    def update(self, position, velocity):
        # A biased speed sensor drifts. Tagged posts supply relative measurements at 10 Hz.
        self.map.predict(velocity * 1.008)
        if self.tick % 5 == 0:
            for key, (x, y) in enumerate(self.markers):
                dx, dy = x - position[0], y - position[1]
                distance = math.hypot(dx, dy)
                if distance <= 3.6:
                    phase = self.tick * .81 + key * 2.4
                    self.map.observe(key, distance + .004 * math.sin(phase),
                                     math.atan2(dy, dx) + .0015 * math.cos(phase))
        self.tick += 1


# A small visual imitation policy. A cyan and an amber course mark can occupy
# the same pixel (independent semantic channels). Out-of-frame marks clip to
# the compass border. Blue is route 0, amber route 1 on every course.
PIXELS = 48
AXIS = np.linspace(-3., 3., PIXELS)
TEXT = ("follow cyan", "follow amber")


def camera(relative):
    """Orthographic semantic image (..., height, width, 2), 12.8 cm per pixel."""
    xy = np.clip(relative, -3., 3.)
    x = np.maximum(0., 1. - abs(xy[..., 0, None] - AXIS) * ((PIXELS - 1) / 6.))
    y = np.maximum(0., 1. - abs(xy[..., 1, None] - AXIS) * ((PIXELS - 1) / 6.))
    return np.einsum("...ci,...cj->...ijc", x, y)


def features(image, words):
    # Separable image pooling, conditioned on a two-word colour vocabulary.
    columns = np.concatenate((image.sum(axis=-3), image.sum(axis=-2)), axis=-2)
    return np.einsum("...ic,...w->...icw", columns, words).reshape(*columns.shape[:-2], -1)


def examples(seed, count):
    rng = np.random.default_rng(seed)
    xy = rng.uniform(-3., 3., (count, 2, 2))
    label = rng.integers(2, size=count)
    target = xy[np.arange(count), label]
    teacher = np.clip(target * [2.64, 2.13], [-.49, -.29], [.85, .29])
    return xy, label, teacher


@lru_cache(maxsize=1)
def fit_vla():
    """Fit once on CPU. No network, training file or race seed needed."""
    xy, labels, actions = examples(413, 4096)
    x = np.concatenate([features(camera(marks), np.eye(2)[words])
                        for marks, words in zip(np.split(xy, 32), np.split(labels, 32))])
    return np.linalg.solve(x.T @ x + .01 * np.eye(x.shape[1]), x.T @ actions)


def vla(image, instruction):
    words = np.array([int(colour in instruction.split()) for colour in ("cyan", "amber")])
    if words.sum() != 1:
        raise ValueError("Specify one visible colour")
    return np.clip(features(image, words) @ fit_vla(), [-.49, -.29], [.85, .29])


def evaluate_vla():
    xy, labels, expert = examples(711, 1024)
    pixels = camera(xy)
    action = features(pixels, np.eye(2)[labels]) @ fit_vla()
    swapped = features(pixels, np.eye(2)[1-labels]) @ fit_vla()
    return dict(n=len(labels), mae_mps=np.mean(abs(action-expert), axis=0).tolist(),
                swapped_mae_mps=np.mean(abs(swapped-expert), axis=0).tolist())


if __name__ == "__main__":
    print(evaluate_vla())
