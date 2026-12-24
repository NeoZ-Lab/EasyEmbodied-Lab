"""Optional independent checks against development, MuJoCo and the local prompt processor."""
from __future__ import annotations

from hashlib import sha256
import os

from ..config import require
from ..records import digest
from ..rua_local import _file_sha
from ..rua_study.inference import _SurfaceProcessor
from ..rua_study.study import WEIGHTS, lines, read
from .engine import load_queue
from .plan import cases, development


def native(root):
    """Repeat the original Panda controller, retaining the monitor after the decision."""
    from panda_lab import assets, experiment
    from ..config import Run
    from ..panda import Options, TASK, _trial

    rows = lines(root / "physics.jsonl")
    assets.verify(assets.directory())
    previous = experiment.configure()
    try:
        for i, (r, (seed, force)) in enumerate(zip(rows, cases(), strict=True), 1):
            cfg = Run(TASK, Options(), ("reuse",), seed, "cpu")
            actual = _trial(cfg, "shift" if force else "normal", seed, force)
            for k in ("id", "start", "tick", "family", "signals", "observation"):
                require(digest(actual[k]) == digest(r[k]), f"{r['id']} changed in {k}")
            for key, branch in actual["outcomes"].items():
                require(branch == {k: r["outcomes"][key][k] for k in branch},
                        f"{r['id']} changed in {key}")
            if i % 20 == 0 or i == len(rows):
                print(f"Verified native Panda {i}/{len(rows)}", flush=True)
    finally:
        experiment.configure(previous)
    return dict(snapshots=len(rows), matching_endpoints=2 * len(rows))


def prompts(root, model):
    os.environ.update(CUDA_VISIBLE_DEVICES="", HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
                      HF_HUB_DISABLE_IMPLICIT_TOKEN="1", TOKENIZERS_PARALLELISM="false")
    from playground.cup_infer import AutoProcessor, decode, text_for

    ready, *answers = lines(root / "votes.jsonl")
    queue, meta = load_queue(root)
    names = ("chat_template.jinja", "config.json", "generation_config.json", "processor_config.json",
             "tokenizer.json", "tokenizer_config.json")
    files = {name: _file_sha(model / name) for name in names if (model / name).is_file()}
    require(files == meta["files"] == ready["files"] and _file_sha(model / "model.safetensors") == WEIGHTS,
            "Model or processor files changed")
    proc = AutoProcessor.from_pretrained(str(model), local_files_only=True, trust_remote_code=False)
    proc.tokenizer.padding_side = "left"
    seen = set()
    for req, pair in zip(queue, answers, strict=True):
        e = req["evidence"]
        images = [decode(x, e["wrist_size"]) for x in e["views"]]
        wrapped = _SurfaceProcessor(proc, e["surface_mm"]) if "surface_mm" in e else proc
        for reverse, ballot in zip((False, True), pair["runs"], strict=True):
            text, _ = text_for(wrapped, e, pair["mode"], reverse)
            batch = proc(text=[text], images=images, padding=True, return_tensors="pt")
            require(sha256(text.encode()).hexdigest() == ballot["prompt_sha"]
                    and len(batch.image_grid_thw) == 2 and int(batch.attention_mask.sum()) == ballot["tokens"],
                    "Token count or rendered prompt changed")
            seen.add(digest([text, e["views"]]))
    require(len(seen) == 2 * len(queue), "Repeated input")
    return dict(distinct_image_prompt_pairs=len(seen), checkpoint=WEIGHTS)


def audit(root, dev, physics, model):
    checked = {}
    if dev:
        require(development(dev) == read(root / "development.json"), "Different development measurements")
        checked["development"] = "verified"
    if physics:
        checked["native"] = native(root)
    if model:
        checked["prompts"] = prompts(root, model)
    return checked
