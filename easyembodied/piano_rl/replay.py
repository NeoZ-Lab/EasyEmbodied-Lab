"""Replay the actual training actions in MuJoCo without an optimizer. Author ZZH."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from importlib.metadata import version
import json
from multiprocessing import get_context
from pathlib import Path

from ..config import require
from ..pianobc.prepare import read
from .design import inputs, parent, verify
from .evaluate import _frozen


def actions(path, rank, workers):
    """Invert the interlaced order of the SB3 vectorized environment."""
    for line in path.read_text().splitlines():
        yield from json.loads(line)[rank::workers]


def _check_rank(job):
    from .environment import Recovery
    directory, train, spec, path, rank = job
    workers = spec["workers"]
    env = Recovery(train, directory, rank, workers, spec["reward"])
    decisions = complete = 0
    done = True
    for event in actions(path, rank, workers):
        if done:
            state, _ = env.reset()
        require(env.observation_space.contains(state) and event["index"] == env.index
                and event["family"] == env.family, "Unexpected training state or family")
        state, reward, done, truncated, info = env.step(event["action"])
        require(not truncated and event["done"] == done and event["terms"] == info["terms"]
                and abs(reward - event["reward"]) < 1e-6, "Training reward or termination changed")
        decisions += 1
        complete += int(done)
    env.close()
    return decisions, complete


def replay(base, out, workers=4):
    require(1 <= workers <= 32, "Invalid number of check workers")
    spec, plan = verify(base, out), inputs(base)
    _frozen(base, out, spec, plan)
    saved = read(out / "actors/settings.json")["versions"]
    require(version("mujoco") == saved["mujoco"], "Use the recorded MuJoCo version")
    actors = read(out / "freeze.json")["actors"]
    with ProcessPoolExecutor(workers, mp_context=get_context("spawn")) as pool:
        for seed in spec["seeds"]:
            log = out / f"actors/rollouts-{seed}.jsonl"
            jobs = ((parent(base), plan["train"], spec, log, rank)
                    for rank in range(spec["workers"]))
            decisions, complete = map(sum, zip(*pool.map(_check_rank, jobs)))
            actor = actors[str(seed)]
            require((decisions, complete) == (actor["transitions"], actor["complete"]),
                    "Missing rollout steps")
            print("Verified PPO seed", seed, "decisions", decisions, "episodes", complete, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=4)
    replay(**vars(parser.parse_args()))
