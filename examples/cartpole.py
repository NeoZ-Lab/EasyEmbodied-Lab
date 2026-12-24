"""A local Gymnasium task loaded with --adapter. Author ZZH."""
from dataclasses import dataclass
from typing import NamedTuple

from easyembodied.config import Task, require
from easyembodied.records import digest


class Observation(NamedTuple):
    position_m: float
    speed_m_s: float
    angle_rad: float
    rate_rad_s: float


@dataclass(frozen=True)
class Options:
    episodes: int = 4

    def validate(self, methods, seed):
        require(type(self.episodes) is int and self.episodes > 0, "Expected a positive episode count")
        return set(Observation._fields)


def run(cfg):
    import gymnasium as gym  # Keep --check usable without the simulator.

    rules = {"right": lambda obs: 1, "angle": lambda obs: int(obs.angle_rad > 0),
             "custom": cfg.choose}
    trials = []
    with gym.make("CartPole-v1") as env:
        horizon = env.spec.max_episode_steps
        require(env.unwrapped.tau == 1 / TASK.hz, "Unexpected simulation clock")
        for seed in range(cfg.seed, cfg.seed + cfg.parameters.episodes):
            cfg.begin_episode()
            decisions, paths = {}, {}
            for name in cfg.methods:
                x, _ = env.reset(seed=seed)
                # Audit the exact reset state. Only the public observation reaches a policy.
                start = digest(env.unwrapped.state.tolist())
                if not paths:
                    initial = Observation(*x.tolist())
                actions, score = [], 0.0
                while True:
                    action = rules[name](Observation(*x.tolist()))
                    require(env.action_space.contains(action), "Choose 0 (left) or 1 (right)")
                    x, reward, terminated, truncated, _ = env.step(action)
                    actions.append(int(action))
                    score += reward
                    if terminated or truncated:
                        break
                decisions[name] = dict(action=name, source="local" if name == "custom" else "rule",
                                       reason=name, first_action=actions[0])
                paths[name] = dict(start=start, final=digest(x.tolist()), action_sha256=digest(actions),
                                   end=len(actions), seconds=len(actions) / TASK.hz, reward=score,
                                   terminated=terminated, truncated=truncated,
                                   ok=truncated and not terminated and len(actions) == horizon)
            require(len({p["start"] for p in paths.values()}) == 1, "Reset mismatch")
            trials.append(dict(id=f"cart-{seed}", group="balance", tick=0, start=start,
                               observation=initial._asdict(), decisions=decisions, outcomes=paths))
    return dict(trials=trials, evidence=dict(origin="gymnasium", hz=TASK.hz, horizon=horizon, models={}))


TASK = Task("cartpole", "cart", "Gymnasium CartPole-v1", "cart.push", 50,
            ("right", "angle"), Options, run)
