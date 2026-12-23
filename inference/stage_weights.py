"""Sequential CUDA inference with one resident Qwen3.5 unit at a time.

Only for the pinned, frozen, batch-one Fast-RUA model in its own RPC process.
There can be no concurrent forwards or retained computation graph.
"""
from functools import partial

import torch
from torch import nn


def _upload(params, module, inputs):
    if not torch.is_inference_mode_enabled() or module.training:
        raise RuntimeError("Streaming is restricted to frozen inference")
    # H2D copies and the following computation share the current CUDA stream.
    for owner, name, cpu, gpu in params:
        gpu.copy_(cpu, non_blocking=True)
        setattr(owner, name, gpu)


def _release(params, module, inputs, output):
    for owner, name, cpu, _ in params:
        setattr(owner, name, cpu)


def install(model):
    if model.training or any(p.requires_grad or p.device.type != "cpu" for p in model.parameters()):
        raise ValueError("Expected a frozen CPU checkpoint")
    lm = model.model.language_model
    # The vision forward reads e.g. pos_embed.weight.device directly.
    # Keep the whole tower together, as well as each complete decoder layer.
    groups = [model.model.visual, lm.embed_tokens, *lm.layers, lm.norm, model.lm_head]
    # A single aligned workspace prevents the allocator from splitting a
    # released embedding into activation buffers before the tied output head.
    def aligned_size(t):
        return (t.numel()*t.element_size()+255)//256*256
    size = max(sum(aligned_size(p) for _,p in group.named_parameters(remove_duplicate=False))
               for group in groups)
    workspace = torch.empty(size,device="cuda",dtype=torch.uint8)
    owners = set()
    pinned = {}
    count = 0
    for group in groups:
        params = []
        offset = 0
        for module in group.modules():
            for name,p in list(module.named_parameters(recurse=False,remove_duplicate=False)):
                if (module,name) in owners:
                    raise ValueError("Overlapping streaming modules")
                owners.add((module,name))
                # The output head and input embeddings share storage. Keep
                # one copy on the host and update each binding separately.
                key = (p.data_ptr(),p.shape,p.stride(),p.dtype)
                if key not in pinned:
                    pinned[key] = nn.Parameter(p.detach().pin_memory(),requires_grad=False)
                    count += p.numel()*p.element_size()
                cpu = pinned[key]
                storage = workspace[offset:offset+cpu.numel()*cpu.element_size()]
                gpu = nn.Parameter(storage.view(cpu.dtype).view_as(cpu),requires_grad=False)
                params.append((module,name,cpu,gpu))
                offset += aligned_size(cpu)
                setattr(module,name,cpu)
        group.register_forward_pre_hook(partial(_upload,params))
        group.register_forward_hook(partial(_release,params),always_call=True)
    if owners != {(m,k) for m in model.modules() for k,_ in m.named_parameters(
            recurse=False,remove_duplicate=False)}:
        raise ValueError("Unexpected Qwen3.5 parameter layout")
    # Small rotary position buffers are shared by layers and stay resident.
    for module in model.modules():
        for name,b in list(module.named_buffers(recurse=False)):
            if b.device.type == "cpu":
                setattr(module,name,b.to("cuda"))
    return dict(offload="pinned-host", execution="cuda", groups=len(groups),
                host_bytes=count, workspace_bytes=size)
