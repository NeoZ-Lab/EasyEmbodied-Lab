"""Native LeRobot dataset, SmolVLA processors and eval_policy with passive observation taps."""
from __future__ import annotations

import base64
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import random
from statistics import mean
from time import perf_counter

import gymnasium as gym
import numpy as np
from PIL import Image
import torch

from lerobot.configs import PreTrainedConfig
from lerobot.datasets.lerobot_dataset import LeRobotDataset
from lerobot.envs import make_env, make_env_pre_post_processors, validate_checkpoint
from lerobot.envs.configs import LiberoEnvConfig
from lerobot.policies.factory import make_pre_post_processors
from lerobot.policies.smolvla.modeling_smolvla import SmolVLAPolicy
from lerobot.scripts.lerobot_eval import eval_policy

from .config import require
from .records import digest
from .resources import PINS, snapshots, verify_installation

STATE = "observation.state"
CAMERAS = ("observation.images.image", "observation.images.image2")


def _seed(seed):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


def _preview(rgb):
    """Presentation only. Hash full input pixels before downsampling."""
    require(rgb.shape == (256, 256, 3) and rgb.dtype == np.uint8, "Unexpected camera format")
    with BytesIO() as buffer:
        Image.fromarray(rgb).resize((144, 144)).save(buffer, "JPEG", quality=83)
        return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")


def _measurement(state, cameras):
    require(state.shape == (8,) and np.isfinite(state).all(), "Invalid LIBERO state")
    return dict(state=state.tolist(), images=[_preview(x) for x in cameras],
                image_sha256=[sha256(x.tobytes()).hexdigest() for x in cameras])


def _action(x):
    require(x.shape == (1, 7) and np.isfinite(x).all(), "Expected one finite action with seven values")
    return x[0].tolist()


class MeasuredPolicy(SmolVLAPolicy):
    """Observe the actual generation boundary, including reuse within an action chunk."""

    def _get_action_chunk(self, *args, **kwargs):
        self.generated = True
        return super()._get_action_chunk(*args, **kwargs)

    def select_action(self, batch, **kwargs):
        require(batch.get("action") is None, "The policy must not see a reference action")
        for key, feature in self.config.input_features.items():
            require(tuple(batch[key].shape) == (1, *feature.shape), f"Unexpected input size for {key}")
        self.generated = False
        start = perf_counter()
        output = super().select_action(batch, **kwargs)
        elapsed = (perf_counter() - start) * 1000
        self.last_input = batch[STATE][0].tolist()
        self.last_call = dict(source="inference" if self.generated else "queue",
                              latency_ms=round(elapsed, 5),
                              model_action=_action(output.detach().cpu().numpy()))
        return output


def _load(paths):
    model = paths["model"]
    config = PreTrainedConfig.from_pretrained(model, local_files_only=True)
    config.device = "cpu"
    # The fine-tuned checkpoint supplies the complete state dict, including the VLM.
    # Build from its pinned local config, avoid a second download of unrelated base weights.
    config.load_vlm_weights = False
    config.vlm_model_name = str(paths["processor"])
    policy = MeasuredPolicy.from_pretrained(model, config=config, local_files_only=True, strict=True)
    policy.eval()
    processors = make_pre_post_processors(
        policy_cfg=config, pretrained_path=str(model),
        preprocessor_overrides={"device_processor": {"device": "cpu"},
                                "tokenizer_processor": {"tokenizer_name": str(paths["processor"])}})
    steps = json.loads((model / "policy_preprocessor.json").read_text())["steps"]
    rename = next(s["config"]["rename_map"] for s in steps if s["registry_name"] == "rename_observations_processor")
    require(set(rename) == set(CAMERAS), "Unexpected checkpoint cameras")
    return policy, processors, rename


def _dataset(root, policy, processors, index):
    pin = PINS["dataset"]
    data = LeRobotDataset(pin["repo_id"], root=root, revision=pin["revision"],
                          episodes=[0], video_backend="pyav")
    sample = data[index]
    require(sample["episode_index"].item() == 0 and sample["frame_index"].item() == index,
            "The sample does not match the requested episode and frame")
    view = _measurement(sample[STATE].numpy(), [
        sample[k].permute(1, 2, 0).mul(255).round().byte().numpy() for k in CAMERAS])
    pre, post = processors
    policy.reset()
    pre.reset()
    post.reset()
    # Explicit projection. Even the demonstration action is excluded from policy inputs.
    batch = pre({k: sample[k] for k in (STATE, *CAMERAS, "task")})
    predicted = post(policy.select_action(batch))
    require(policy.generated, "Expected fresh inference on a dataset frame")
    return dict(repo_id=pin["repo_id"], episode=0, frame=index, frames=len(data), fps=data.fps,
                total_episodes=data.meta.total_episodes, task=sample["task"], **view,
                prediction=_action(predicted.cpu().numpy()), action=sample["action"].tolist(),
                normalized_state=policy.last_input, **policy.last_call)


class Trace(gym.vector.VectorWrapper):
    """Retain observations and the exact postprocessed arrays passed to the simulator."""

    def __init__(self, env, policy):
        super().__init__(env)
        self.policy = policy
        self.episodes = []

    def call(self, name, *args, **kwargs):
        return self.env.call(name, *args, **kwargs)

    def get_attr(self, name):
        return self.env.get_attr(name)

    def _frame(self, obs):
        return dict(tick=len(self.frames),
                    **_measurement(obs[STATE][0], [obs[k][0] for k in CAMERAS]))

    def reset(self, **kwargs):
        obs, info = self.env.reset(**kwargs)
        self.frames = []
        self.frames.append(self._frame(obs))
        self.episodes.append((self.call("task_description")[0], self.frames))
        return obs, info

    def step(self, actions):
        sent = _action(actions)
        obs, reward, terminated, truncated, info = self.env.step(actions)
        self.frames[-1].update(action=sent, reward=float(reward[0]), terminated=bool(terminated[0]),
                               truncated=bool(truncated[0]), normalized_state=self.policy.last_input,
                               **self.policy.last_call)
        self.frames.append(self._frame(obs))
        return obs, reward, terminated, truncated, info


def _episode(task, frames, native, opt, horizon):
    steps = len(frames) - 1
    actions = frames[:-1]
    latencies = [s["latency_ms"] for s in actions if s["source"] == "inference"]
    require(steps > 0 and actions[0]["source"] == "inference" and latencies,
            "No model-generated action for the first physics step")
    require(np.isclose(sum(f["reward"] for f in actions), native["sum_reward"]), "Reward mismatch")
    success = bool(native["success"])
    limited = opt.max_steps is not None and opt.max_steps < horizon
    outcome = dict(ok=success, end=steps, seconds=steps / 20, reward=float(native["sum_reward"]),
                   failure=None if success else ("short_test" if limited else "horizon"),
                   final=digest(frames[-1]), model_calls=len(latencies), latency_ms=mean(latencies),
                   action_sha256=digest([f["action"] for f in actions]))
    group = f"{opt.suite}-{opt.task_id}"
    return dict(id=f"{group}-{native['episode_ix']}", group=group, tick=0, seed=int(native["seed"]),
                reset_index=int(native["episode_ix"]),
                start=digest(frames[0]["state"] + frames[0]["image_sha256"]),
                observation=dict(task=task, **{k: frames[0][k] for k in ("state", "images", "image_sha256")}),
                decisions={"smolvla": dict(action="smolvla", reason="rollout", source="smolvla")},
                outcomes={"smolvla": outcome}, streams={"smolvla": frames})


def evaluate(cfg):
    settings = cfg.parameters
    require(os.environ.get("HF_HUB_OFFLINE") == "1"
            and (Path(os.environ.get("LIBERO_CONFIG_PATH", "")) / "config.yaml").is_file(),
            "Prepare the isolated research environment with tools/research.sh prepare")
    require(cfg.device == "cpu" and PINS["model"]["repo_id"] == settings.model,
            "Use the verified CPU checkpoint")
    verify_installation()
    torch.set_num_threads(settings.threads)
    _seed(cfg.seed)
    paths = snapshots()
    start = perf_counter()
    policy, processors, rename = _load(paths)
    load_s = perf_counter() - start
    with torch.inference_mode():
        sample = _dataset(paths["dataset"], policy, processors, settings.dataset_frame)
    # The dataset example must not determine the sampled action noise or queued actions in simulation.
    _seed(cfg.seed)
    env_cfg = LiberoEnvConfig(task=settings.suite, task_ids=[settings.task_id],
                              observation_width=256, observation_height=256, fps=20,
                              hard_reset=True, init_states=True, control_mode="relative")
    raw = make_env(env_cfg, n_envs=1, use_async_envs=False)[settings.suite][settings.task_id]
    try:
        env_pre, env_post = make_env_pre_post_processors(env_cfg, policy.config)
        validate_checkpoint(raw.descriptor, policy.config, rename, env_preprocessor=env_pre,
                            env_postprocessor=env_post)
        horizon = raw.call("_max_episode_steps")[0]
        env = Trace(raw, policy)
        with torch.no_grad():
            info = eval_policy(env, policy, env_pre, env_post, *processors,
                               n_episodes=settings.episodes, start_seed=cfg.seed,
                               max_episodes_rendered=0, max_episode_steps=settings.max_steps)
        trials = [_episode(task, frames, native, settings, horizon)
                  for (task, frames), native in zip(env.episodes, info["per_episode"], strict=True)]
    finally:
        raw.close()
    require(len(trials) == settings.episodes, "Native evaluator returned an incomplete batch")
    upstream = {k: {p: v for p, v in pin.items() if p != "files"} for k, pin in PINS.items()}
    aggregate = json.loads(json.dumps(info["aggregated"], default=lambda x: x.item()))
    evidence = dict(origin="libero", hz=20, models={"SmolVLA": "live"}, dataset=sample,
                    upstream=upstream, pinned_sha256=digest(PINS), load_s=load_s,
                    parameters=sum(p.numel() for p in policy.parameters()),
                    chunk_size=policy.config.chunk_size, n_action_steps=policy.config.n_action_steps,
                    denoising_steps=policy.config.num_steps, rename_map=rename,
                    native_horizon=horizon, native=aggregate, control_mode="relative",
                    scope="short_test" if settings.max_steps and settings.max_steps < horizon else "native",
                    reset="fixed", renderer=os.environ.get("MUJOCO_GL"))
    return dict(trials=trials, evidence=evidence)
