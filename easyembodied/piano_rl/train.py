"""Online PPO updates on newly simulated G1 trajectories. The GRU remains frozen."""
from __future__ import annotations

from contextlib import contextmanager
from functools import partial
from importlib.metadata import version
import os
from time import perf_counter

import numpy as np

from ..config import require
from ..pianobc.prepare import checksum, write
from ..records import digest, encode
from .design import inputs, parent, training_case, verify
from .policy import ACTIONS, FEATURES, Actor


def _prepare(device):
    import torch

    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    if device == "cuda":
        visible = os.environ.get("CUDA_VISIBLE_DEVICES", "")
        require(visible and "," not in visible and torch.cuda.device_count() == 1,
                "Expose one available CUDA device")
        require(os.environ.get("CUBLAS_WORKSPACE_CONFIG") == ":4096:8", "Configure deterministic cuBLAS")
        free, total = torch.cuda.mem_get_info()
        require(free >= 4 * 1024**3, "Need at least 4 GiB of available GPU memory")
        torch.cuda.set_per_process_memory_fraction(min(1., 2 * 1024**3 / total))
        torch.cuda.reset_peak_memory_stats()


@contextmanager
def _vector(train, base_dir, spec):
    from stable_baselines3.common.vec_env import SubprocVecEnv
    from .environment import Recovery

    count = spec["workers"]
    fns = [partial(Recovery, train, base_dir, i, count, spec["reward"]) for i in range(count)]
    env = SubprocVecEnv(fns, start_method="spawn")
    try:
        yield env
    finally:
        env.close()


def _export(model, spec, seed, path):
    import torch

    body = model.policy.mlp_extractor.policy_net
    layers = [body[0], body[2], model.policy.action_net]
    weights = [p.detach().cpu().tolist() for layer in layers for p in (layer.weight, layer.bias)]
    actor = dict(version=1, author="ZZH", base=spec["base"], plan=digest(spec),
                 seed=seed, features=FEATURES, actions=ACTIONS, weights=weights)
    write(path, dict(actor, sha256=digest(actor)))
    deployed = Actor(path, spec["base"])
    actual = model.rollout_buffer.observations.reshape(-1, len(FEATURES))
    with torch.inference_mode():
        states = torch.as_tensor(actual, device=model.device)
        ref = model.policy.get_distribution(states).distribution.probs.cpu().numpy()
    chosen, released = zip(*(deployed.predict(x) for x in actual))
    gap = float(np.max(np.abs(np.asarray(released) - ref[:, 1])))
    require(gap < 3e-5 and np.array_equal(chosen, np.argmax(ref, axis=1)), "Actor port drift")
    return dict(sha256=deployed.sha256, probes=len(actual), max_abs=gap, decision_mismatch=0)


def fit(base, out, device):
    spec = verify(base, out)
    train = inputs(base)["train"]
    _prepare(device)
    import torch
    from stable_baselines3 import PPO
    from stable_baselines3.common.callbacks import BaseCallback

    class Audit(BaseCallback):
        def __init__(self, path):
            super().__init__()
            self.path = path
            self.visited = set()
            self.complete = 0
            self.rows = []
            self.updates = []

        def _on_step(self):
            infos = self.locals["infos"]
            for i, row in enumerate(infos):
                require(training_case(train, row["index"])[0] == row["family"],
                        "Unexpected training family")
                self.visited.add(row["family"])
                self.complete += int("end" in row)
                self.rows.append(dict(index=row["index"], family=row["family"], terms=row["terms"],
                                      action=int(self.locals["actions"][i]),
                                      reward=float(self.locals["rewards"][i]), done="end" in row))
            return True

        def _on_rollout_end(self):
            require(len(self.rows) == spec["rollout"], "Incomplete PPO update")
            score = float(np.mean([r["reward"] for r in self.rows]))
            self.updates.append(dict(mean_reward=score, episodes=self.complete,
                                     released=sum(r["action"] for r in self.rows),
                                     contacts=sum(r["terms"]["hit"] for r in self.rows),
                                     extras=sum(r["terms"]["extra"] for r in self.rows)))
            with self.path.open("a", encoding="utf-8") as f:
                f.write(encode(self.rows) + "\n")
            self.rows.clear()
            print("Rollout", len(self.updates), "completed", self.complete,
                  "parents", len(self.visited), "reward", round(score, 4), flush=True)

    folder = out / "actors"
    folder.mkdir()
    settings = dict(device=device, plan=digest(spec), training_parents=sorted(train),
                    gpu=torch.cuda.get_device_name() if device == "cuda" else None,
                    versions={k: version(k) for k in ("stable-baselines3", "gymnasium", "torch",
                                                      "numpy", "mujoco")})
    write(folder / "settings.json", settings)
    fitted = {}
    for seed in spec["seeds"]:
        print("Training seed", seed, "on", device, flush=True)
        start = perf_counter()
        log = Audit(folder / f"rollouts-{seed}.jsonl")
        with _vector(train, parent(base), spec) as env:
            model = PPO("MlpPolicy", env, device=device, seed=seed, **spec["ppo"],
                        n_steps=spec["rollout"] // spec["workers"],
                        policy_kwargs={"net_arch": [16, 16]}, verbose=0)
            require(model.device.type == device, "Unexpected device fallback")
            model.learn(spec["rollout"] * spec["updates"], callback=log)
            require(len(log.updates) == spec["updates"] and log.visited <= set(train),
                    "Incomplete training")
            result = _export(model, spec, seed, folder / f"ppo-{seed}.json")
            result.update(seed=seed, seconds=perf_counter()-start, complete=log.complete,
                          peak_mib=torch.cuda.max_memory_allocated()/2**20 if device=="cuda" else None,
                          parents=len(log.visited), transitions=model.num_timesteps,
                          rollouts=checksum(log.path), curve=log.updates)
            fitted[str(seed)] = result
            print("Exported", seed, result["probes"], "checks", result["max_abs"], flush=True)
            del model, log
    write(out / "freeze.json", dict(plan=digest(spec), settings=checksum(folder / "settings.json"),
                                    actors=fitted))
