"""Frozen V-JEPA 2.1 ViT-g/384 pair encoder. Uses the training preprocessor directly."""
import sys

import numpy as np
from PIL import Image
from safetensors.torch import load_file
import torch

from paths import DATA
from inference.teacher_weights import MODEL

sys.path.insert(0, str(DATA/"deps/openpi-jepawam/scripts"))
from precompute_vjepa_pair_targets import import_vjepa_factory, preprocess_image


def pair_array(first, second):
    a, b = [preprocess_image(Image.fromarray(im)) for im in (first, second)]
    return np.stack([a, b], axis=1)[None]


class Teacher:
    def __init__(self):
        factory = import_vjepa_factory(DATA/"deps/vjepa2")
        net = factory(patch_size=16, img_size=(384, 384), num_frames=16, tubelet_size=2,
                      use_sdpa=True, use_silu=False, wide_silu=True, uniform_power=False,
                      use_rope=True, img_temporal_dim_size=1, interpolate_rope=True)
        missing, unexpected = net.load_state_dict(load_file(str(MODEL), device="cpu"), strict=False)
        if unexpected or any("pos_embed" not in key for key in missing):
            raise ValueError(f"Teacher checkpoint mismatch {missing} {unexpected}")
        self.net = net.eval().requires_grad_(False).to(device="cuda", dtype=torch.bfloat16)
        self.info = dict(model="V-JEPA 2.1 ViT-g/384", dtype="bfloat16",
                         parameters=sum(p.numel() for p in net.parameters()), offset=31)

    @torch.inference_mode()
    def __call__(self, request, arrays):
        pair = pair_array(arrays["source"], arrays["target"])
        output = self.net(torch.from_numpy(pair).to(device="cuda", dtype=torch.bfloat16))
        if isinstance(output, list):
            output = output[-1]
        if tuple(output.shape) != (1, 576, 1408):
            raise ValueError(f"Invalid teacher shape {output.shape}")
        result = output[0].to(device="cpu", dtype=torch.float16).numpy()
        if not np.isfinite(result).all():
            raise FloatingPointError("Teacher produced non-finite values")
        return dict(peak_mib=round(torch.cuda.max_memory_allocated()/1024**2)), {"target": result}
