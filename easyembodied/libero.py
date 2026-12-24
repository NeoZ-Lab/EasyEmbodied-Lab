"""Thin binding for the LeRobot LIBERO example. No learning dependencies at preflight."""
from __future__ import annotations
from dataclasses import dataclass

from .config import Task, require

SUITES = ("libero_spatial", "libero_object", "libero_goal", "libero_10")


@dataclass(frozen=True)
class Options:
    model: str = "lerobot/smolvla_libero"
    suite: str = "libero_spatial"
    task_id: int = 0
    episodes: int = 1
    dataset_frame: int = 0
    max_steps: int | None = None
    threads: int = 4

    def validate(self, methods, seed):
        require(self.model == "lerobot/smolvla_libero", "Use the pinned SmolVLA checkpoint")
        require(self.suite in SUITES, f"Choose a suite from {SUITES}")
        require(type(self.task_id) is int and 0 <= self.task_id < 10, "Expected a task ID in 0..9")
        require(type(self.episodes) is int and 1 <= self.episodes <= 50, "Expected 1..50 fixed starts")
        require(seed + self.episodes <= 2**31, "Episode seeds must fit a signed 32-bit integer")
        require(type(self.dataset_frame) is int and 0 <= self.dataset_frame < 214,
                "Episode 0 contains frames 0..213")
        require(self.max_steps is None or type(self.max_steps) is int and self.max_steps > 0,
                "Use a positive step cap or null for a native episode")
        require(type(self.threads) is int and 1 <= self.threads <= 64, "Expected 1..64 CPU threads")
        return {"observation.images.image", "observation.images.image2", "observation.state", "task"}


def run(cfg):
    from .smolvla import evaluate
    return evaluate(cfg)


TASK = Task("libero", "franka-panda", "lerobot.eval_policy", "libero.relative7", 20,
            ("smolvla",), Options, run, custom=False, modules=("smolvla", "resources"))
