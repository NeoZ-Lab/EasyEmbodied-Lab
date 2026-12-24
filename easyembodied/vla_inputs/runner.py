"""Capture live frames and run single-factor CUDA probes on immutable observations. Author ZZH."""
from __future__ import annotations

from datetime import datetime, timezone
from importlib.metadata import version
import json
import os
import platform

import torch
from PIL import Image

from ..vla_study import runner as native
from ..vla_study.protocol import check, digest, file_hash, write
from ..vla_study.runner import CAMERAS, GIB, STATE, _raw_hash
from lerobot.utils.constants import OBS_LANGUAGE_ATTENTION_MASK, OBS_LANGUAGE_TOKENS
from .protocol import HERE, PROMPTS, VARIANTS, instruction, masks, plan, seed


def _gpu():
    check(torch.cuda.is_available() and torch.cuda.device_count() == 1, "Need one CUDA device")
    props = torch.cuda.get_device_properties(0)
    check("GPU-" + str(props.uuid) == os.environ["CUDA_VISIBLE_DEVICES"], "Unexpected GPU")
    torch.cuda.set_per_process_memory_fraction(3 * GIB / props.total_memory, device=0)
    torch.use_deterministic_algorithms(True)
    torch.set_num_threads(2)
    check(torch.cuda.mem_get_info()[0] >= 6 * GIB, "Insufficient free GPU memory")
    return dict(name=props.name, cuda=torch.version.cuda, device="cuda:0", uuid_sha256=digest(str(props.uuid)),
                allocator_limit_gib=3, deterministic=torch.are_deterministic_algorithms_enabled())


def _pixels(x):
    check(tuple(x.shape) == (1, 3, 256, 256), "Unexpected camera shape")
    return x[0].permute(1, 2, 0).mul(255).round().byte().cpu().numpy()


class Capture:
    """Tap after environment preprocessing and before checkpoint preprocessing."""

    def __init__(self, pre, policy, ticks):
        self.pre = pre
        self.policy = policy
        self.ticks = ticks
        self.frames = {}
        self.steps = pre.steps

    def reset(self):
        self.pre.reset()

    def __call__(self, obs):
        tick = self.policy.tick
        if tick in self.ticks:
            check(tick not in self.frames, "Repeated tick")
            raw = {k: obs[k].cpu().clone() for k in (*CAMERAS, STATE)}
            self.frames[tick] = (raw, list(obs["task"]))
        return self.pre(obs)


@torch.no_grad()
def _probe(raw, spec, tick, variant, policy, processors, rename):
    pre, post = processors
    policy.reset()
    pre.reset()
    post.reset()
    policy.tick = tick
    policy.noise_base = seed(spec, tick, variant) - tick
    obs = {key: value.clone() for key, value in raw.items()}
    for key, black in zip(CAMERAS, masks(variant), strict=True):
        if black:
            obs[key].zero_()
    text = instruction(spec["suite"], variant)
    obs["task"] = [text]
    batch = pre(obs)
    images = [_raw_hash(_pixels(batch[rename[k]])) for k in CAMERAS]
    language = dict(tokens=batch[OBS_LANGUAGE_TOKENS][0].tolist(),
                    attention=batch[OBS_LANGUAGE_ATTENTION_MASK][0].tolist())
    with torch.inference_mode():
        policy.select_action(batch)
    commands = post(policy.chunk[0].clone())
    check(tuple(commands.shape) == (50, 7), "Unexpected command block")
    return dict(**policy.last, command=commands.tolist(), image_sha256=images, prompt=text, **language)


def _capture(out, policy, processors, rename, spec, ticks):
    tap = Capture(processors[0], policy, ticks)
    row = native._episode(spec, policy, (tap, processors[1]), rename)
    shots = {}
    for tick, (raw, text) in tap.frames.items():
        live = row["frames"][tick]
        check(text == [PROMPTS[spec["suite"]]] and raw[STATE][0].tolist() == live["state"], "Frame mismatch")
        png = {}
        for key, expected in zip(CAMERAS, live["image_sha256"], strict=True):
            pixels = _pixels(raw[key])
            check(_raw_hash(pixels) == expected, "Mismatched camera")
            path = out / f"{spec['case']}-{tick}-{key.rsplit('.', 1)[-1]}.png"
            Image.fromarray(pixels).save(path)
            png[path.name] = file_hash(path)
        probes = {v: _probe(raw, spec, tick, v, policy, processors, rename) for v in VARIANTS}
        replay = probes["replay"]
        check(replay["chunk"] == live["chunk"] and replay["noise_sha256"] == live["noise_sha256"]
              and replay["command"][0] == live["action"], "Replay of original observation failed")
        shots[str(tick)] = dict(png=png, probes=probes)
        print(f"{spec['case']} tick={tick} replay=exact variants={len(probes)}")
    return dict(prefix=row, shots=shots)


def run(out, lab, smoke):
    check(os.environ.get("HF_HUB_OFFLINE") == "1", "Use the offline launcher")
    out.mkdir(parents=True, exist_ok=False)
    design = plan(smoke)
    write(out / "plan.json", design)
    gpu = _gpu()
    paths = native._configure(lab)
    (out / "stats.json").write_bytes((paths["dataset"] / "meta/stats.json").read_bytes())
    policy, processors, rename = native._load(paths)
    versions = {key: version(key) for key in ("lerobot", "hf-libero", "mujoco", "torch", "torchvision",
                                             "numpy", "gymnasium", "robosuite", "transformers", "triton", "pillow")}
    sources = {p.relative_to(HERE.parent).as_posix(): file_hash(p) for folder in (HERE, native.HERE)
               for p in (folder / "protocol.py", folder / "runner.py", folder / "__main__.py", folder / "__init__.py")}
    sources["vla_inputs/run.sh"] = file_hash(HERE / "run.sh")
    manifest = dict(start_utc=datetime.now(timezone.utc).isoformat(), plan_sha256=digest(design),
                    gpu=gpu, versions=versions, python=platform.python_version(), sources=sources,
                    parameters=sum(p.numel() for p in policy.parameters()),
                    parameter_dtypes=sorted({str(p.dtype) for p in policy.parameters()}),
                    renderer="Mesa software EGL", skipped_praxis_compile=native._praxis_skipped, rename=rename)
    write(out / "manifest.json", manifest)
    print(json.dumps(manifest))
    hashes = {}
    for pos, spec in enumerate(design["runs"], 1):
        record = _capture(out, policy, processors, rename, spec, design["ticks"])
        name = spec["id"] + ".json"
        write(out / name, record)
        hashes[name] = digest(record)
        print(f"{pos}/{len(design['runs'])} peak={torch.cuda.max_memory_reserved() / GIB:.2f} GiB")
    write(out / "complete.json", dict(finish_utc=datetime.now(timezone.utc).isoformat(),
                                      manifest_sha256=digest(manifest), episodes=hashes,
                                      peak_allocated=torch.cuda.max_memory_allocated(),
                                      peak_reserved=torch.cuda.max_memory_reserved()))
