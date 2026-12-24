"""One synchronous native LeRobot evaluator on one CUDA device. Author ZZH."""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
from importlib.metadata import version
from importlib.util import find_spec
import json
import os
from pathlib import Path
import platform
import random
from time import perf_counter
from unittest.mock import patch

import gymnasium as gym
import numpy as np
import torch
from torch.nn.attention.flex_attention import flex_attention

from .protocol import HERE, PINS, check, digest, file_hash, plan, write

# LeRobot 0.7.1 imports Praxis eagerly even for SmolVLA. Its dynamic attention wrapper
# requests an Inductor option unknown to torch 2.9.1. Bypass just that unused wrapper
# while importing the registry. Leave all installed files and SmolVLA unmodified.
_compile = torch.compile
_praxis_skipped = False


def _compat_compile(fn=None, *args, **kwargs):
    global _praxis_skipped
    if (torch.__version__.split("+")[0] == "2.9.1" and fn is flex_attention
            and kwargs == {"dynamic": True, "options": {"test_configs.force_filter_reduction_configs": True}}):
        _praxis_skipped = True
        return fn
    return _compile(fn, *args, **kwargs)


with patch.object(torch, "compile", _compat_compile):
    from lerobot.policies.factory import make_pre_post_processors

from lerobot.configs import PreTrainedConfig
from lerobot.envs import make_env, make_env_pre_post_processors, validate_checkpoint
from lerobot.envs.configs import LiberoEnvConfig
from lerobot.policies.smolvla.modeling_smolvla import SmolVLAPolicy
from lerobot.scripts.lerobot_eval import eval_policy

CAMERAS = ("observation.images.image", "observation.images.image2")
STATE = "observation.state"
GIB = 1024 ** 3


def _configure(lab):
    """Read verified snapshots directly, with all writable state inside the new environment."""
    paths = {}
    for kind in ("model", "processor", "dataset"):
        pin = PINS[kind]
        prefix = "datasets--" if kind == "dataset" else "models--"
        repo = prefix + pin["repo_id"].replace("/", "--")
        root = lab / "cache/huggingface/hub" / repo / "snapshots" / pin["revision"]
        for name, expected in pin["files"].items():
            if kind != "dataset" or name == "meta/stats.json":
                check(file_hash(root / name) == expected, f"Checksum mismatch for {kind}/{name}")
        paths[kind] = root
    source = json.loads((lab / "config/libero/config.yaml").read_text())
    assets = Path(source["assets"]).resolve(strict=True)
    files = {p.relative_to(assets).as_posix(): file_hash(p) for p in sorted(assets.rglob("*"))
             if p.is_file() and not any(s.startswith(".") for s in p.relative_to(assets).parts)}
    check(len(files) == PINS["assets"]["count"] and digest(files) == PINS["assets"]["sha256"],
          "LIBERO assets differ from the pinned tree")
    folder = Path(os.environ["LIBERO_CONFIG_PATH"])
    check(Path.home().resolve() == folder.parents[1].resolve() / "home", "Use the isolated launcher")
    target = Path.home() / ".cache/libero/assets"
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        target.symlink_to(assets)
    check(target.resolve() == assets, "Different LIBERO assets already present")
    root = Path(find_spec("libero").submodule_search_locations[0]) / "libero"
    config = dict(benchmark_root=str(root), bddl_files=str(root / "bddl_files"),
                  init_states=str(root / "init_files"), assets=str(assets),
                  datasets=str(folder.parents[1] / "datasets"))
    folder.mkdir(exist_ok=True, parents=True)
    path = folder / "config.yaml"
    if not path.exists():
        write(path, config)
    check(json.loads(path.read_text()) == config, "Unexpected LIBERO configuration")
    # robosuite 1.4 assumes that an EGL index is a CUDA ordinal at import.
    # Mesa is a separate CPU renderer. Give it the software device index only
    # when building its render context, keeping CUDA visibility constant.
    import robosuite.utils.binding_utils  # noqa: F401
    os.environ["MUJOCO_EGL_DEVICE_ID"] = os.environ["VLA_MESA_DEVICE_ID"]
    return paths


def _gpu():
    check(torch.cuda.is_available() and torch.cuda.device_count() == 1, "Need one visible CUDA device")
    props = torch.cuda.get_device_properties(0)
    check("GPU-" + str(props.uuid) == os.environ["CUDA_VISIBLE_DEVICES"], "CUDA device mismatch")
    torch.cuda.set_per_process_memory_fraction(10 * GIB / props.total_memory, device=0)
    torch.use_deterministic_algorithms(True)
    torch.set_num_threads(2)
    check(torch.cuda.mem_get_info()[0] >= 11 * GIB, "Insufficient free GPU memory")
    return dict(name=props.name, device="cuda:0", capability=[props.major, props.minor],
                cuda=torch.version.cuda, allocator_limit_gib=10, uuid_sha256=digest(str(props.uuid)))


def _raw_hash(array):
    return sha256(array.tobytes()).hexdigest()


class MeasuredPolicy(SmolVLAPolicy):
    def _get_action_chunk(self, batch, **kwargs):
        # The same tick in each paired condition gets the same random draw. No
        # seed, future observation, label or reference action enters the policy.
        seed = self.noise_base + self.tick
        generator = torch.Generator(device="cuda").manual_seed(seed)
        self.noise = torch.normal(0.0, 1.0, size=(1, self.config.chunk_size, self.config.max_action_dim),
                                  device="cuda", generator=generator, dtype=torch.float32)
        self.chunk = super()._get_action_chunk(batch, noise=self.noise)
        return self.chunk

    def select_action(self, batch, **kwargs):
        check(batch.get("action") is None and all(x.is_cuda for x in batch.values() if torch.is_tensor(x)),
              "Expected CUDA observations without a reference action")
        for key, feature in self.config.input_features.items():
            check(tuple(batch[key].shape) == (1, *feature.shape), f"Wrong policy input for {key}")
        self.chunk = None
        torch.cuda.synchronize()
        start = perf_counter()
        action = super().select_action(batch, **kwargs)
        torch.cuda.synchronize()
        latency = (perf_counter() - start) * 1000
        check(action.is_cuda and action.shape == (1, 7), "Expected one CUDA action")
        self.last = dict(select_ms=latency, normalized_state=batch[STATE][0].tolist(),
                         model_action=action[0].tolist())
        if self.chunk is not None:
            check(self.chunk.is_cuda and self.chunk.shape == (1, 50, 7), "Expected a full CUDA chunk")
            self.last.update(chunk=self.chunk[0].tolist(), noise_seed=self.noise_base + self.tick,
                             noise_sha256=_raw_hash(self.noise.cpu().numpy()))
        self.tick += 1
        return action


def _load(paths):
    model = paths["model"]
    config = PreTrainedConfig.from_pretrained(model, local_files_only=True)
    config.device = "cuda"
    config.load_vlm_weights = False
    config.vlm_model_name = str(paths["processor"])
    check((config.chunk_size, config.n_action_steps, config.num_steps) == (50, 10, 10)
          and not config.compile_model and not config.use_amp, "Unexpected checkpoint settings")
    policy = MeasuredPolicy.from_pretrained(model, config=config, local_files_only=True, strict=True)
    policy.eval()
    check(all(p.is_cuda for p in policy.parameters()), "All model parameters must reside on the GPU")
    processors = make_pre_post_processors(
        policy_cfg=config, pretrained_path=str(model),
        preprocessor_overrides={"device_processor": {"device": "cuda"},
                                "tokenizer_processor": {"tokenizer_name": str(paths["processor"])}})
    steps = json.loads((model / "policy_preprocessor.json").read_text())["steps"]
    rename = next(s["config"]["rename_map"] for s in steps if s["registry_name"] == "rename_observations_processor")
    check(set(rename) == set(CAMERAS), "Unexpected checkpoint cameras")
    return policy, processors, rename


class Trace(gym.vector.VectorWrapper):
    """Observe the canonical sensors and the exact commands at env.step."""

    def __init__(self, env, policy):
        super().__init__(env)
        self.policy = policy
        self.frames = []

    def call(self, name, *args, **kwargs):
        return self.env.call(name, *args, **kwargs)

    def get_attr(self, name):
        return self.env.get_attr(name)

    def capture(self, obs):
        images = [obs[k][0] for k in CAMERAS]
        check(all(x.shape == (256, 256, 3) and x.dtype == np.uint8 for x in images), "Unexpected camera")
        self.frames.append(dict(tick=len(self.frames), state=obs[STATE][0].tolist(),
                                image_sha256=[_raw_hash(x) for x in images]))

    def reset(self, **kwargs):
        check(not self.frames, "Unexpected double reset")
        obs, info = self.env.reset(**kwargs)
        self.capture(obs)
        return obs, info

    def step(self, actions):
        sent = actions[0].tolist()
        obs, reward, term, trunc, info = self.env.step(actions)
        self.frames[-1].update(action=sent, reward=float(reward[0]), terminated=bool(term[0]),
                               truncated=bool(trunc[0]), success=bool(info["is_success"][0]), **self.policy.last)
        self.capture(obs)
        return obs, reward, term, trunc, info


def _episode(spec, policy, processors, rename):
    suite, task_id = spec["suite"], spec["task_id"]
    seed = spec["env_seed"]
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    policy.config.n_action_steps = spec["stride"]
    policy.noise_base, policy.tick = spec["noise_base"], 0
    cfg = LiberoEnvConfig(task=suite, task_ids=[task_id], observation_width=256, observation_height=256,
                          fps=20, hard_reset=True, init_states=True, control_mode="relative")
    raw = make_env(cfg, n_envs=1, use_async_envs=False)[suite][task_id]
    try:
        pre, post = make_env_pre_post_processors(cfg, policy.config)
        validate_checkpoint(raw.descriptor, policy.config, rename, env_preprocessor=pre, env_postprocessor=post)
        check(raw.call("_max_episode_steps") == (spec["horizon"],), "Native deadline changed")
        # LeRobot 0.7.1 exposes no public reset-index setter. Use the single
        # synchronous environment's actual LIBERO index and check advancement.
        native = raw._envs[0]
        check(native.num_steps_wait == 10 and native.control_freq == 20 and native.hard_reset
              and spec["reset"] < len(native._init_states), "Invalid native reset")
        native.init_state_id = spec["reset"]
        reset_hash = _raw_hash(native._init_states[native.init_state_id])
        env = Trace(raw, policy)
        with torch.no_grad():
            result = eval_policy(env, policy, pre, post, *processors, n_episodes=1, start_seed=seed,
                                 max_episodes_rendered=0, max_episode_steps=spec["limit"])
        check(native.init_state_id == spec["reset"] + 1, "LIBERO reset did not advance exactly once")
        check(policy.tick == len(env.frames) - 1, "Expected one command per physics step")
        return dict(spec=spec, instruction=raw.call("task_description")[0], reset_sha256=reset_hash,
                    bddl_sha256=file_hash(Path(native._task_bddl_file)), frames=env.frames,
                    native=json.loads(json.dumps(result, default=lambda x: x.item())))
    finally:
        raw.close()


def run(lab, out, smoke=False):
    check(os.environ.get("HF_HUB_OFFLINE") == "1", "Use the offline launcher")
    out.mkdir(parents=True, exist_ok=False)
    design = plan(smoke)
    write(out / "plan.json", design)
    gpu = _gpu()
    paths = _configure(lab)
    stats = paths["dataset"] / "meta/stats.json"
    (out / "stats.json").write_bytes(stats.read_bytes())
    policy, processors, rename = _load(paths)
    versions = {key: version(key) for key in ("lerobot", "hf-libero", "mujoco", "torch", "torchvision",
                                             "numpy", "gymnasium", "robosuite", "transformers", "triton")}
    sources = {name: file_hash(HERE / name) for name in ("__init__.py", "__main__.py", "protocol.py", "runner.py")}
    manifest = dict(start_utc=datetime.now(timezone.utc).isoformat(), plan_sha256=digest(design),
                    gpu=gpu, versions=versions, python=platform.python_version(), sources=sources,
                    launcher_sha256=file_hash(HERE.parents[1] / "tools/vla_study.sh"),
                    runner_sha256=digest(sources), parameters=sum(p.numel() for p in policy.parameters()),
                    parameter_dtypes=sorted({str(p.dtype) for p in policy.parameters()}),
                    renderer="Mesa software EGL", torch_deterministic=torch.are_deterministic_algorithms_enabled(),
                    skipped_praxis_compile=_praxis_skipped, rename=rename)
    write(out / "manifest.json", manifest)
    print(json.dumps(manifest))
    hashes = {}
    for position, spec in enumerate(design["runs"], 1):
        row = _episode(spec, policy, processors, rename)
        name = spec["id"] + ".json"
        write(out / name, row)
        hashes[name] = digest(row)
        summary = row["native"]["aggregated"]
        print(f"{position}/{len(design['runs'])} {spec['id']} ok={summary['n_success']} "
              f"steps={len(row['frames']) - 1} time={summary['eval_s']:.2f}s "
              f"peak={torch.cuda.max_memory_reserved() / GIB:.2f} GiB")
    write(out / "complete.json", dict(finish_utc=datetime.now(timezone.utc).isoformat(),
                                      manifest_sha256=digest(manifest), episodes=hashes,
                                      peak_allocated=torch.cuda.max_memory_allocated(),
                                      peak_reserved=torch.cuda.max_memory_reserved()))
