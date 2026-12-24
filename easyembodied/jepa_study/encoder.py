"""Local-only adapter for the frozen ViT-g target encoder. No model downloads."""
from __future__ import annotations

from contextlib import contextmanager
from importlib.metadata import version
from pathlib import Path
import sys
from time import perf_counter
from unittest.mock import patch

from .design import MODEL_SHA, check, file_hash

RELEASE = "204698b45b3712590f06245fbfba32d3be539812"
UPSTREAM = {
    "app/vjepa_2_1/models/vision_transformer.py":
        "d2932eabeba684d8f558302a13cfd4be70a0170ee5112f5a794652d0a29089b9",
    "app/vjepa_2_1/models/utils/modules.py":
        "64be6a87bd9f18d385f4e44186db3347d1665e18a1f0511d51d3b305531562e2",
    "app/vjepa_2_1/models/utils/patch_embed.py":
        "29e11ab97ab3ccdef107d6a7d0d7b374b58e712076cc3561f07b7e603c9b5165",
    "src/masks/utils.py":
        "833f111a0fa5ffdbd3a6412e2dace2517c3c178f49c14f8bb631d9f6a070dfd0",
    "src/utils/tensors.py":
        "782b58bd2af456e184750e5318ab773105108383f61b280fe4c7a90f46add2c8",
}


@contextmanager
def encoder(source, checkpoint, batch):
    """Run in a dedicated process with a single explicitly selected CUDA device."""
    import torch
    from safetensors.torch import load_file

    check(1 <= batch <= 12, "Choose batch size 1 to 12")
    check(torch.cuda.device_count() == 1 and torch.cuda.is_bf16_supported(),
          "Expose one bfloat16-capable GPU with CUDA_VISIBLE_DEVICES")
    props = torch.cuda.get_device_properties(0)
    free, total = torch.cuda.mem_get_info()
    check(free >= 8 * 1024**3, "Need 8 GiB free before loading the encoder")
    torch.cuda.set_per_process_memory_fraction(min(1., 7 * 1024**3 / total))
    source = source.resolve()
    paths = {p: file_hash(source / p) for p in UPSTREAM}
    check(paths == UPSTREAM, f"Expected V-JEPA source revision {RELEASE}")
    check(file_hash(checkpoint) == MODEL_SHA, "V-JEPA target checkpoint differs from the pinned copy")
    versions = {k: version(k) for k in ("torch", "numpy", "Pillow", "safetensors", "timm", "einops")}
    info = dict(gpu=props.name, initial_free_mib=free // 1024**2, versions=versions,
                source_files=paths, revision=RELEASE, checkpoint=MODEL_SHA, batch=batch, dtype="bfloat16")
    # Only use a trusted upstream checkout. It executes Python on import.
    sys.path.insert(0, str(source))
    try:
        from app.vjepa_2_1.models import vision_transformer as vit
        from app.vjepa_2_1.models.utils import modules
        check(source in Path(vit.__file__).resolve().parents
              and source in Path(modules.__file__).resolve().parents,
              "V-JEPA is already imported from a different directory")
        rotate = modules.rotate_queries_or_keys

        def same_dtype(x, *args, **kwargs):
            # Interpolated RoPE can promote q/k to fp32 while v remains bf16 in SDPA.
            return rotate(x, *args, **kwargs).to(x.dtype)

        with patch.object(modules, "rotate_queries_or_keys", same_dtype):
            net = vit.vit_giant_xformers(patch_size=16, img_size=(384, 384), num_frames=16,
                                         tubelet_size=2, use_sdpa=True, use_rope=True,
                                         img_temporal_dim_size=1, interpolate_rope=True)
            net.load_state_dict(load_file(str(checkpoint), device="cpu"), strict=True, assign=True)
            net.eval().requires_grad_(False).to(device="cuda", dtype=torch.bfloat16)
            info["parameters"] = sum(p.numel() for p in net.parameters())
            yield net, info
            torch.cuda.synchronize()
            info["peak_allocated_mib"] = torch.cuda.max_memory_allocated() // 1024**2
            info["peak_reserved_mib"] = torch.cuda.max_memory_reserved() // 1024**2
    finally:
        sys.path.remove(str(source))


def features(net, batch):
    """[B,4,H,W,3] uint8 RGB -> [B,2816] fp32, preserving the two temporal bins."""
    import numpy as np
    from PIL import Image
    import torch

    check(batch.ndim == 5 and batch.shape[1] == 4 and batch.shape[-1] == 3 and batch.dtype == np.uint8,
          "Expected a batch of four RGB frames")
    with torch.inference_mode():
        resized = np.stack([np.asarray(Image.fromarray(frame).resize((384, 384), Image.Resampling.BICUBIC))
                            for clip in batch for frame in clip])
        x = torch.as_tensor(resized, device="cuda", dtype=torch.float32).div_(255.)
        x = x.sub_(x.new_tensor([.485, .456, .406])).div_(x.new_tensor([.229, .224, .225]))
        x = x.view(len(batch), 4, 384, 384, 3).permute(0, 4, 1, 2, 3).contiguous()
        tokens = net(x.to(torch.bfloat16))
        check(tuple(tokens.shape) == (len(batch), 1152, 1408), "Unexpected V-JEPA token layout")
        pooled = tokens.view(len(batch), 2, 576, 1408).float().mean(dim=2).flatten(1)
        out = pooled.cpu().numpy()
        check(np.isfinite(out).all(), "Non-finite embeddings")
        return out


def profile(net, sample):
    """Synchronous wall times including resizing, transfers and spatial pooling, for one clip."""
    import torch
    timings = []
    for _ in range(21):
        torch.cuda.synchronize()
        t = perf_counter()
        features(net, sample)
        torch.cuda.synchronize()
        timings.append((perf_counter() - t) * 1000)
    return dict(first_ms=timings[0], warm_ms=timings[1:])
