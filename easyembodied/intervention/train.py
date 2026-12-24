"""Full batch multi-task regression from measured paired outcomes. Torch is opt-in."""
import os
from pathlib import Path
from time import perf_counter

from ..config import require
from ..records import digest, local_sources
from .integrity import load_data
from .model import DIMS, FIELDS, features, load_model, predict
from .study import COST, VIEWS, file_hash, manifest, write


def _cut(train, view):
    """Fit a one-dimensional baseline on training utility only, including both extremes."""
    pairs = sorted((features(r["observation"], view)[0], r["label"]["delta"]) for r in train)
    cuts = [-1.] + sorted({value for value, _ in pairs})
    return max(cuts, key=lambda cut: sum(gain for value, gain in pairs if value > cut))


def _sample(rows, view, torch, device):
    xs, ys = [], []
    for row in rows:
        t = row["label"]
        a, b = (row["outcomes"][k] for k in ("reuse", "inspect"))
        xs.append(features(row["observation"], view))
        ys.append([t["rescue"] + 2 * t["harm"], t["seconds"] / COST["deadline_s"],
                   b["realigns"] - a["realigns"], b["violations"] - a["violations"], t["delta"]])
    return tuple(torch.tensor(v, dtype=torch.float32, device=device) for v in (xs, ys))


def _delta(out):
    p = out[:, :3].softmax(-1)
    return (p[:, 1] - p[:, 2] + COST["second"] * COST["deadline_s"] * out[:, 3]
            - COST["check"] - COST["realign"] * out[:, 4] - COST["violation"] * out[:, 5])


def _run(torch, device, view, seed, data, epochs, inventory):
    train, val = data["train"], data["validation"]
    nn = torch.nn
    torch.manual_seed(seed)
    raw_x, y = _sample(train, view, torch, device)
    val_x, _ = _sample(val, view, torch, device)
    center = raw_x.mean(0)
    scale = raw_x.std(0, unbiased=False).clamp(min=1e-5)
    x, xv = (raw_x - center) / scale, (val_x - center) / scale
    a, b, c = DIMS
    net = nn.Sequential(nn.Linear(x.size(1), a), nn.SiLU(), nn.Linear(a, b), nn.SiLU(),
                        nn.Linear(b, c)).to(device)
    opt = torch.optim.AdamW(net.parameters(), lr=0.01, weight_decay=0.001)
    best = None
    history = []
    for epoch in range(1, epochs + 1):
        opt.zero_grad(set_to_none=True)
        z = net(x)
        loss = (nn.functional.cross_entropy(z[:, :3], y[:, 0].long())
                + nn.functional.mse_loss(z[:, 3:], y[:, 1:4])
                + nn.functional.mse_loss(_delta(z), y[:, 4]))
        loss.backward()
        opt.step()
        if epoch % 10 and epoch != epochs:
            continue
        with torch.no_grad():
            delta = _delta(net(xv)).tolist()
            expected = [r["outcomes"]["inspect" if d > 0 else "reuse"]["utility"]
                        for d, r in zip(delta, val, strict=True)]
            mean_u = sum(expected) / len(expected)
            history.append(dict(epoch=epoch, loss_before_step=loss.item(), validation_u=mean_u))
            if best and mean_u <= best["validation_u"] and epoch < epochs:
                continue
            layers = [dict(weight=layer.weight.tolist(), bias=layer.bias.tolist())
                      for layer in net if isinstance(layer, nn.Linear)]
            model = dict(schema=1, cost=COST, data=inventory, view=view, fields=FIELDS[view],
                         epoch=epoch, seed=seed, mean=center.tolist(), scale=scale.tolist(),
                         layers=layers, validation_u=mean_u, probe=dict(
                             x=raw_x[0].tolist(), delta=_delta(net(x[:1])).item()))
            model["sha256"] = digest(model)
            if best is None or mean_u > best["validation_u"]:
                best = model
                best_delta = delta
    out = [predict(best, row["observation"])["delta"] for row in val]
    errors = [abs(a - b) for a, b in zip(out, best_delta, strict=True)]
    require(max(errors) < 1e-4 and all((a > 0) == (b > 0) for a, b in zip(out, best_delta, strict=True)),
            "Portable inference diverged on validation")
    return best, model, dict(history=history, max_delta_error=max(errors))


def train(root: Path, device: str):
    """Freeze all seed checkpoints and validation picks before the first test rollout."""
    require(device in ("cpu", "cuda"), "Expected cpu or cuda")
    if device == "cuda":
        os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
    import torch
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    if device == "cuda":
        require(torch.cuda.is_available(), "CUDA device unavailable")
        require(torch.cuda.device_count() == 1, "Select a single GPU via CUDA_VISIBLE_DEVICES")
        torch.backends.cuda.matmul.allow_tf32 = False
    spec = manifest(root)
    data = load_data(root, ("train", "validation"))
    inventory = {k: file_hash(root / f"{k}.jsonl") for k in data}
    plan = spec["plan"]
    fit = root / "fit"
    fit.mkdir()
    choices, checksums = {}, {}
    cuts = {view: _cut(data["train"], view) for view in ("depth", "jepa")}
    stats = dict(torch=str(torch.__version__), device=device, runs={})
    if device == "cuda":
        stats.update(gpu=torch.cuda.get_device_name(), cuda=torch.version.cuda)
    checks = local_sources(*[f"easyembodied/intervention/{name}.py" for name in
                             ("study", "integrity", "model", "train")])
    for view in VIEWS:
        options = []
        for seed in sorted(plan["fit_seeds"]):
            start = perf_counter()
            selected, final, metrics = _run(torch, device, view, seed, data, plan["epochs"], inventory)
            metrics.update(seconds=perf_counter() - start, epoch=selected["epoch"],
                           validation_u=selected["validation_u"])
            key = f"{view}-{seed}"
            write(fit / f"{key}-last.json", final)
            dst = fit / f"{key}.json"
            write(dst, selected)
            checksums[key] = file_hash(dst)
            options.append(load_model(dst))
            stats["runs"][key] = metrics
            print(f"{key} epoch {metrics['epoch']} validation {metrics['validation_u']:.6f}", flush=True)
        picked = max(options, key=lambda m: m["validation_u"])
        choices[view] = dict(seed=picked["seed"], epoch=picked["epoch"])
        write(fit / f"{view}.json", picked)
        checksums[view] = file_hash(fit / f"{view}.json")
    if device == "cuda":
        stats.update(peak_allocated=torch.cuda.max_memory_allocated(), peak_reserved=torch.cuda.max_memory_reserved())
    write(fit / "training.json", stats)
    write(fit / "freeze.json", dict(manifest=digest(spec), data=inventory, models=checksums,
                                    choices=choices, cuts=cuts, sources=checks))
    print("Frozen", choices)
