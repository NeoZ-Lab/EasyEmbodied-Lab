"""Optional CPU verification against local checkpoint files and the exact rendered prompts."""
from hashlib import sha256
import os

from ..config import require
from ..records import digest
from ..rua_local import _file_sha
from .inference import _SurfaceProcessor
from .study import WEIGHTS, lines, load_queue


def audit(root, model):
    os.environ.update(CUDA_VISIBLE_DEVICES="", HF_HUB_OFFLINE="1", HF_HUB_DISABLE_IMPLICIT_TOKEN="1",
                      HF_HUB_DISABLE_TELEMETRY="1", TOKENIZERS_PARALLELISM="false")
    from playground.cup_infer import AutoProcessor, decode, text_for

    ready, *answers = lines(root / "votes.jsonl")
    queue = load_queue(root)
    names = ("chat_template.jinja", "config.json", "generation_config.json", "processor_config.json",
             "tokenizer.json", "tokenizer_config.json")
    files = {name: _file_sha(model / name) for name in names if (model / name).is_file()}
    require(files == ready["files"] and _file_sha(model / "model.safetensors") == ready["model_sha256"] == WEIGHTS,
            "Local model or processor files differ")
    proc = AutoProcessor.from_pretrained(str(model), local_files_only=True, trust_remote_code=False)
    proc.tokenizer.padding_side = "left"
    seen = set()
    for q, answer in zip(queue, answers, strict=True):
        e = q["evidence"]
        wrapper = _SurfaceProcessor(proc, e["surface_mm"]) if "surface_mm" in e else proc
        images = [decode(v, e["wrist_size"]) for v in e["views"]]
        for reverse, run in zip((False, True), answer["runs"], strict=True):
            text, _ = text_for(wrapper, e, answer["mode"], reverse)
            require(run["prompt_sha"] == sha256(text.encode()).hexdigest(), "Rendered prompt mismatch")
            batch = proc(text=[text], images=images, padding=True, return_tensors="pt")
            require(len(batch.image_grid_thw) == 2 and run["tokens"] == int(batch.attention_mask.sum()),
                    "Image or token count mismatch")
            seen.add(digest([text, e["views"]]))
    require(len(seen) == 2 * len(queue), "Unnecessary duplicate model input")
    return dict(distinct_image_prompt_pairs=len(seen), checkpoint=WEIGHTS)


def audit_physics(root):
    """Re-run the uninstrumented Panda controller, including JEPA after the decision."""
    from panda_lab import assets, experiment
    from ..config import Run
    from ..panda import Options, TASK, _trial
    from .study import cases, manifest

    rows = lines(root / "physics.jsonl")
    todo = cases(manifest(root))
    assets.verify(assets.directory())
    previous = experiment.configure()
    try:
        for i, (row, (seed, force)) in enumerate(zip(rows, todo, strict=True), 1):
            cfg = Run(TASK, Options(), ("reuse",), seed, "cpu")
            native = _trial(cfg, "shift" if force else "normal", seed, force)
            for key in ("id", "family", "start", "tick", "observation", "signals"):
                require(digest(native[key]) == digest(row[key]), f"{row['id']} differs in {key}")
            for action, branch in native["outcomes"].items():
                require(branch == {k: row["outcomes"][action][k] for k in branch},
                        f"{row['id']} differs for {action}")
            if i % 6 == 0 or i == len(rows):
                print(f"Checked native Panda {i}/{len(rows)}", flush=True)
    finally:
        experiment.configure(previous)
    return dict(snapshots=len(rows), matched_endpoints=2 * len(rows))
