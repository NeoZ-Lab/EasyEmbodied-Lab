"""Fit binary key requests in PyTorch or a state-only LeRobot ACT action chunk."""
from __future__ import annotations

from copy import deepcopy
from time import perf_counter
from importlib.metadata import version

import numpy as np
import torch
from torch import nn
from torch.nn.functional import binary_cross_entropy_with_logits as bce

from ..config import require
from ..data import COLUMNS, KEYS
from ..records import local_sources
from .collection import KINDS, SEEDS, protocol
from .policy import CHUNK, CONSUME, HISTORY, WIDTH, features, native_input, sigmoid, OBS_ENV, OBS_STATE
from .prepare import arrays, checksum, read, write

EPOCHS = 32
BATCH = 1024
THRESHOLDS = tuple(i / 20 for i in range(1, 20))
GROUPS = {"compact": KINDS[:-1], "act": ("chunk",), "all": KINDS}


class Recurrent(nn.Module):
    def __init__(self, width):
        super().__init__()
        self.gru = nn.GRU(width, WIDTH, batch_first=True)
        self.head = nn.Linear(WIDTH, 5)

    def forward(self, x, valid):
        h, _ = self.gru(x)
        return self.head(h[torch.arange(len(x), device=x.device), valid - 1])


def make_act(device):
    from lerobot.policies.act.configuration_act import ACTConfig
    from lerobot.policies.act.modeling_act import ACTPolicy
    from lerobot.configs.types import FeatureType, PolicyFeature

    cfg = ACTConfig(input_features={
        OBS_STATE: PolicyFeature(type=FeatureType.STATE, shape=(20,)),
        OBS_ENV: PolicyFeature(type=FeatureType.ENV, shape=(12,))},
        output_features={"action": PolicyFeature(type=FeatureType.ACTION, shape=(5,))},
        chunk_size=CHUNK, n_action_steps=CONSUME, device=device, dim_model=48,
        n_heads=4, n_encoder_layers=1, n_decoder_layers=1, dim_feedforward=96,
        latent_dim=8, use_vae=False, dropout=0., push_to_hub=False,
        pretrained_backbone_weights=None, optimizer_lr=.002)
    model = ACTPolicy(cfg).to(device)
    return model, cfg.get_optimizer_preset().build(model.get_optim_params())


def build(kind, device):
    if kind == "chunk":
        return make_act(device)
    if kind == "mlp":
        model = nn.Sequential(nn.Linear(32, WIDTH), nn.Tanh(), nn.Linear(WIDTH, WIDTH),
                              nn.Tanh(), nn.Linear(WIDTH, 5))
    else:
        model = Recurrent(12 if kind == "score_gru" else 32)
    model.to(device)
    return model, torch.optim.AdamW(model.parameters(), lr=.004, weight_decay=.0001)


def windows(x, y, ends, kind):
    """Right-pad histories and futures, masking the loss and gathering the last valid state."""
    row = np.arange(len(x))
    length = np.diff(ends)
    require(ends[0] == 0 and ends[-1] == len(x) == len(y) and (length > 0).all(), "Bad boundaries")
    start = np.repeat(ends[:-1], length)
    age = row - start
    if kind == "chunk":
        idx = row[:, None] + np.arange(CHUNK)[None, :]
        valid = idx < np.repeat(ends[1:], length)[:, None]
        targets = y[np.where(valid, idx, 0)] * valid[..., None]
        return x, targets, valid, age % CONSUME
    if kind == "mlp":
        return x, y, np.ones(len(y), np.int64), age
    available = np.minimum(age + 1, HISTORY)
    span = np.arange(HISTORY)[None, :]
    idx = row[:, None] - available[:, None] + 1 + span
    valid = span < available[:, None]
    return x[np.where(valid, idx, 0)] * valid[..., None], y, available, age


def tensors(batch, kind, mean, scale, device):
    raw, y, ends = batch
    x = np.clip((features(raw, kind) - mean) / scale, -8, 8)
    a, b, valid, offset = windows(x, y, ends, kind)
    return tuple(torch.as_tensor(v, device=device) for v in (a, b, valid)), offset


def logits(model, kind, x, valid):
    if kind == "chunk":
        # Keep the upstream transformer, optimizer, checkpoints and action queue.
        # The five binary buttons require a masked BCE head instead of continuous L1.
        return model.model(native_input(x))[0]
    if kind == "mlp":
        return model(x)
    return model(x, valid)


def objective(z, targets, valid, weight):
    loss = bce(z, targets, pos_weight=weight, reduction="none")
    if z.ndim == 3:
        return (loss * valid.unsqueeze(-1)).sum() / (valid.sum() * z.shape[-1])
    return loss.mean()


@torch.inference_mode()
def validation(model, kind, batch, offset):
    model.eval()
    x, _, length = batch
    scores = torch.cat([logits(model, kind, xx, v) for xx, v in
                        zip(x.split(BATCH), length.split(BATCH), strict=True)]).cpu().numpy()
    if kind == "chunk":
        # Follow the exact queue cadence after each episode reset.
        scores = scores[np.arange(len(scores)) - offset, offset]
    return scores


def request_metrics(y, positive):
    tp = int((positive & y).sum())
    fp = int((positive & ~y).sum())
    fn = int((~positive & y).sum())
    return dict(tp=tp, fp=fp, fn=fn, micro_f1=2 * tp / max(1, 2 * tp + fp + fn),
                wrong_requests=int((positive != y).any(axis=1).sum()), frames=len(y))


def select(z, y):
    scores, y = sigmoid(z), y.astype(bool)
    candidates = [dict(threshold=t, **request_metrics(y, scores >= t)) for t in THRESHOLDS]
    best = max(candidates, key=lambda r: (r["micro_f1"], -abs(r["threshold"] - .5)))
    best["bce"] = float(np.logaddexp(0., np.where(y, -z, z)).mean(dtype=np.float64))
    return best


def checkpoint(directory, model, kind, seed, mean, scale, selection, probe):
    directory.mkdir()
    if kind == "chunk":
        model.config.device = "cpu"
        model.save_pretrained(directory)
        files = ("model.safetensors", "config.json")
    else:
        np.savez(directory / "weights.npz",
                 **{k: v.detach().cpu().numpy() for k, v in model.state_dict().items()})
        files = ("weights.npz",)
    write(directory / "probe.json", probe)
    spec = dict(version=1, author="ZZH", hz=25, kind=kind, seed=seed, keys=KEYS, columns=COLUMNS,
                mean=mean.tolist(), scale=scale.tolist(), threshold=selection["threshold"],
                validation=selection, files={f: checksum(directory / f) for f in files},
                probe_sha256=checksum(directory / "probe.json"))
    write(directory / "policy.json", spec)
    return checksum(directory / "policy.json")


def train(path, kind, seed, train_data, val_data, device):
    path.mkdir()
    torch.manual_seed(seed)
    if device == "cuda":
        torch.cuda.reset_peak_memory_stats()
    start = perf_counter()
    x = features(train_data[0], kind)
    mean = x.mean(axis=0, dtype=np.float64).astype(np.float32)
    scale = np.maximum(1e-6, x.std(axis=0, dtype=np.float64)).astype(np.float32)
    counts = train_data[1].sum(axis=0)
    require((counts > 0).all(), "Every key needs demonstrations")
    weight = torch.as_tensor((len(x) - counts) / counts, device=device)
    train_batch, _ = tensors(train_data, kind, mean, scale, device)
    valid, cadence = tensors(val_data, kind, mean, scale, device)
    model, optimizer = build(kind, device)
    history, best = [], None
    for epoch in range(1, EPOCHS + 1):
        model.train()
        total = torch.zeros((), device=device)
        for rows in torch.randperm(len(x), device=device).split(BATCH):
            inputs, labels, mask = (a[rows] for a in train_batch)
            optimizer.zero_grad(set_to_none=True)
            loss = objective(logits(model, kind, inputs, mask), labels, mask, weight)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.)
            optimizer.step()
            total += loss.detach() * len(rows)
        z = validation(model, kind, valid, cadence)
        current = dict(epoch=epoch, train_loss=float(total / len(x)), **select(z, val_data[1]))
        history.append(current)
        rank = (current["micro_f1"], -current["bce"], -abs(current["threshold"] - .5))
        if best is None or rank > best[0]:
            best = rank, current, deepcopy(model.state_dict()), z[:32]
        if epoch % 8 == 0:
            print(f"{kind}-{seed} epoch {epoch} validation F1 {current['micro_f1']:.6f}", flush=True)

    saved = {}
    for name, selection, predictions in (("final", current, z[:32]), ("selected", best[1], best[3])):
        if name == "selected":
            model.load_state_dict(best[2])
        probe = {"x": val_data[0][:32].tolist(), "scores": sigmoid(predictions).tolist()}
        saved[name] = checkpoint(path / name, model, kind, seed, mean, scale, selection, probe)
    stats = dict(kind=kind, seed=seed, parameters=sum(v.numel() for v in model.parameters()),
                 device=device, positive_weights=weight.tolist(), selected=best[1], final=current,
                 history=history, saved=saved, seconds=perf_counter() - start,
                 peak_cuda_allocated_mib=torch.cuda.max_memory_allocated() / 2**20 if device == "cuda" else None,
                 peak_cuda_reserved_mib=torch.cuda.max_memory_reserved() / 2**20 if device == "cuda" else None)
    write(path / "history.json", stats)
    print(f"{kind}-{seed} selected epoch {best[1]['epoch']}, {stats['seconds']:.1f}s", flush=True)
    return saved


def fit(source, out, device, group="all"):
    if device == "cuda":
        require(torch.cuda.is_available(), "CUDA requested but unavailable")
    torch.use_deterministic_algorithms(True)
    a, b = (arrays(source, s) for s in ("train", "validation"))
    out.mkdir(parents=True, exist_ok=False)
    kinds = GROUPS[group]
    packages = ["torch", "numpy"] + (["lerobot"] if "chunk" in kinds else [])
    settings = dict(protocol=protocol(), input_hash=checksum(source / "prepared.json"),
                    input_splits=read(source / "prepared.json")["splits"], seeds=SEEDS,
                    epochs=EPOCHS, batch=BATCH, thresholds=THRESHOLDS,
                    sources=local_sources(*(f"easyembodied/pianobc/{m}.py" for m in
                                          ("collection", "prepare", "fit", "policy"))),
                    kinds=kinds, device=device, versions={k: version(k) for k in packages},
                    gpu=torch.cuda.get_device_name() if device == "cuda" else None)
    write(out / "settings.json", settings)
    models = {}
    for kind in kinds:
        for seed in SEEDS:
            name = f"{kind}-{seed}"
            models[name] = train(out / name, kind, seed, a, b, device)
    write(out / "models.json", {"settings": checksum(out / "settings.json"), "models": models})
