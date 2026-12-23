"""Batch-one inference for the authors' two LIBERO step-29999 checkpoints."""
from functools import lru_cache
import json

import jax
import jax.numpy as jnp
import numpy as np
from openpi.models import model, pi0_config
from openpi.shared import nnx_utils
from openpi_client import image_tools
import sentencepiece

from paths import DATA


def quantiles(stats):
    low, high = (np.asarray(stats[k], dtype=np.float32) for k in ("q01", "q99"))
    return low, high - low + np.float32(1e-6)


class Inputs:
    def __init__(self, folder):
        path = folder/"assets/physical-intelligence/libero/norm_stats.json"
        stats = json.loads(path.read_text())["norm_stats"]
        self.states = quantiles(stats["state"])
        self.actions = quantiles(stats["actions"])
        tokenizer = DATA/"models/paligemma_tokenizer.model"
        self.sp = sentencepiece.SentencePieceProcessor(model_file=str(tokenizer))

    @lru_cache(maxsize=64)
    def tokenize(self, prompt):
        # Both released LIBERO variants explicitly set discrete_state_input=False.
        clean = prompt.strip().replace("_", " ").replace("\n", " ")
        ids = self.sp.encode(clean, add_bos=True) + self.sp.encode("\n")
        length = min(len(ids), 200)
        tokens = np.zeros((1, 200), dtype=np.int32)
        tokens[0, :length] = ids[:length]
        return tokens, (np.arange(200) < length)[None]

    def __call__(self, prompt, front, wrist, state):
        low, scale = self.states
        state = (np.asarray(state, dtype=np.float32) - low) * 2 / scale - 1
        if state.shape != (8,) or not np.isfinite(state).all():
            raise ValueError("Invalid robot observation")
        tokens, mask = self.tokenize(prompt)
        # The simulator already applied the LIBERO 180-degree camera rotation.
        front, wrist = [image_tools.resize_with_pad(v, 224, 224)[None] for v in (front, wrist)]
        data = dict(state=np.pad(state, (0, 24))[None],
                    image=dict(base_0_rgb=front, left_wrist_0_rgb=wrist,
                               right_wrist_0_rgb=np.zeros_like(front)),
                    image_mask=dict(base_0_rgb=np.array([True]), left_wrist_0_rgb=np.array([True]),
                                    right_wrist_0_rgb=np.array([False])),
                    tokenized_prompt=tokens, tokenized_prompt_mask=mask)
        return model.Observation.from_dict(jax.tree.map(jnp.asarray, data))

    def decode(self, raw):
        low, scale = self.actions
        actions = (np.asarray(raw[0, :, :7], dtype=np.float32) + 1) * .5 * scale + low
        if actions.shape != (10, 7) or not np.isfinite(actions).all():
            raise ValueError("Invalid predicted action block")
        return actions


class Pi05:
    def __init__(self, name):
        if len(jax.devices("gpu")) != 1:
            raise RuntimeError("Expected exactly one visible GPU")
        path = DATA/"models"/name
        self.inputs = Inputs(path)
        self.aux = name == "pi05-jepa"
        cfg = pi0_config.Pi0Config(pi05=True, action_horizon=10, discrete_state_input=False,
                                   use_vjepa_aux=self.aux, vjepa_action_attends_queries=False)
        params = model.restore_params(path/"params", dtype=jnp.bfloat16)
        self.net = cfg.load(params, remove_extra_params=False)
        self.sample = nnx_utils.module_jit(self.net.sample_actions, static_argnames=("return_probe",))
        self.info = dict(model=name, device=jax.devices()[0].device_kind,
                         parameters=sum(int(a.size) for a in jax.tree.leaves(params)),
                         dtype="bfloat16", horizon=10, steps=10)

    def __call__(self, request, arrays):
        obs = self.inputs(request["prompt"], **arrays)
        key = jax.random.key(int(request["key"]))
        readout = request.get("readout", True)
        if readout:
            raw, probes = self.sample(key, obs, return_probe=True)
        else:
            raw, probes = self.sample(key, obs, return_probe=False), {}
        result = {"actions": self.inputs.decode(raw)}
        for name, probe in probes.items():
            tensor = np.asarray(probe[0])
            expected = {"z": (4096,), "q": (2048,), "prediction": (576, 1408)}[name]
            if tensor.shape != expected or not np.isfinite(tensor).all():
                raise ValueError(f"Invalid {name} probe {tensor.shape}")
            result[name] = tensor
        mem = jax.devices()[0].memory_stats()
        return dict(peak_mib=round(mem.get("peak_bytes_in_use", 0)/1024**2)), result
