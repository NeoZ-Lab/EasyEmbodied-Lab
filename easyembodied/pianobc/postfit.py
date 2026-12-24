"""Fine-tune each MLP on its own additional training states. Keep the original BC frozen."""
from __future__ import annotations

from copy import deepcopy
from time import perf_counter

import numpy as np
import torch

from ..config import require
from ..records import digest, local_sources
from .collection import SEEDS, scores
from .fit import BATCH, build, checkpoint, objective, select, tensors, validation
from .policy import Policy
from .prepare import arrays, checksum, read, write


def _extra(feedback, manifest, spec, seed):
    entry = manifest["data"][str(seed)]
    archive = feedback / f"feedback-{seed}.npz"
    require(entry["sha256"] == checksum(archive), "Changed feedback data")
    with np.load(archive, allow_pickle=False) as a:
        x, y, ends = a["x"], a["y"], a["ends"]
    require(len(ends) == len(spec["panel"]) + 1 and len(spec["panel"]) == len(entry["records"])
            and x.shape == (int(ends[-1]), 32) and y.shape == (len(x), 5)
            and np.isfinite(x).all() and np.isin(y, [0, 1]).all(), "Invalid relabelled rows")
    for row, panel, n in zip(entry["records"], spec["panel"], np.diff(ends), strict=True):
        name, _, step, delay, slot = panel
        require((row["family"], row["step"], row["delay"], row["slot"], row["frames"])
                == (name, step, delay, slot, n), "Inconsistent feedback provenance")
    return x, y


def _continue(path, source, seed, device, full, extra, valid, epochs, lr):
    start = perf_counter()
    torch.manual_seed(seed)
    if device == "cuda":
        torch.cuda.reset_peak_memory_stats()
    path.mkdir()
    initial = Policy(source)
    model, optimizer = build("mlp", device)
    model.load_state_dict({k: torch.from_numpy(a) for k, a in initial.w.items()})
    for group in optimizer.param_groups:
        group["lr"] = lr
    # Preserve the original transform, class weights and validation panel.
    mean, scale = initial.mean, initial.scale
    counts = full[1].sum(axis=0)
    weight = torch.as_tensor((len(full[1]) - counts) / counts, device=device)
    x, y = (np.concatenate([a, b]) for a, b in zip(full[:2], extra, strict=True))
    # MLP inputs have no temporal context. No adjacent rows are used in a prediction.
    augmented = (x, y, np.array([0, len(y)], dtype=np.int64))
    train, _ = tensors(augmented, "mlp", mean, scale, device)
    val, offset = tensors(valid, "mlp", mean, scale, device)
    trace, best = [], None
    for epoch in range(1, epochs + 1):
        model.train()
        total = torch.zeros((), device=device)
        for rows in torch.randperm(len(x), device=device).split(BATCH):
            a, b, mask = (z[rows] for z in train)
            optimizer.zero_grad(set_to_none=True)
            loss = objective(model(a), b, mask, weight)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.)
            optimizer.step()
            total += loss.detach() * len(rows)
        fresh = validation(model, "mlp", val, offset)
        current = dict(epoch=epoch, train_loss=float(total / len(y)), **select(fresh, valid[1]))
        trace.append(current)
        rank = current["micro_f1"], -current["bce"], -abs(current["threshold"] - .5)
        if best is None or rank > best[0]:
            best = rank, current, deepcopy(model.state_dict()), fresh[:32]
    saved = {}
    for name, selection, z in (("final", current, fresh[:32]), ("selected", best[1], best[3])):
        if name == "selected":
            model.load_state_dict(best[2])
        probe = dict(x=valid[0][:32].tolist(), scores=torch.sigmoid(torch.from_numpy(z)).tolist())
        saved[name] = checkpoint(path / name, model, "mlp", seed, mean, scale, selection, probe)
    write(path / "history.json", dict(kind="dagger", seed=seed, parent=initial.sha256,
          device=device, parameters=sum(v.numel() for v in model.parameters()),
          selected=best[1], final=current, history=trace, saved=saved,
          seconds=perf_counter() - start, original_rows=len(full[1]), extra_rows=len(extra[1]),
          peak_cuda_allocated_mib=torch.cuda.max_memory_allocated() / 2**20 if device == "cuda" else None,
          peak_cuda_reserved_mib=torch.cuda.max_memory_reserved() / 2**20 if device == "cuda" else None))
    print(seed, "selected", best[1], flush=True)
    return saved


def postfit(source, base, feedback, out, device):
    torch.use_deterministic_algorithms(True)
    spec = read(feedback / "protocol.json")
    manifest = read(feedback / "manifest.json")
    train = scores()["train"]
    require(spec["split"] == "train" and all(train.get(row[0]) == row[1] for row in spec["panel"])
            and manifest["protocol"] == digest(spec)
            and spec["source"] == checksum(source / "prepared.json")
            and spec["base"] == checksum(base / "models.json"), "Unexpected feedback source")
    full, valid = (arrays(source, s) for s in ("train", "validation"))
    settings = read(base / "settings.json")
    ref = read(base / "models.json")
    require(settings["input_hash"] == spec["source"]
            and checksum(base / "settings.json") == ref["settings"], "Wrong student checkpoint")
    out.mkdir(parents=True, exist_ok=False)
    settings.update(kinds=["dagger"], epochs=spec["epochs"], learning_rate=spec["learning_rate"],
                    feedback=checksum(feedback / "manifest.json"), device=device,
                    additional=local_sources("easyembodied/pianobc/postfit.py"),
                    gpu=torch.cuda.get_device_name() if device == "cuda" else None)
    write(out / "settings.json", settings)
    results = {}
    for seed in SEEDS:
        path = base / f"mlp-{seed}" / "selected"
        require(checksum(path / "policy.json") == ref["models"][f"mlp-{seed}"]["selected"],
                "Replaced student model")
        extra = _extra(feedback, manifest, spec, seed)
        name = f"dagger-{seed}"
        results[name] = _continue(out / name, path, seed, device, full, extra, valid,
                                  spec["epochs"], spec["learning_rate"])
    write(out / "models.json", dict(settings=checksum(out / "settings.json"), models=results))
