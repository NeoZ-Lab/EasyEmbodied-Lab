"""Optional, local two-order Fast-RUA voting. Only the worker imports ML libraries."""
from __future__ import annotations

import argparse
import base64
from contextlib import redirect_stdout
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import sys
from time import perf_counter

_SIZE = 47
_MAX_BYTES = 16384


def digest(evidence):
    """Stable signature for the complete visible input, excluding the caller's ID."""
    src = json.dumps(evidence, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(src.encode()).hexdigest()


def _check(condition):
    if not condition:
        raise ValueError("Invalid RUA request")


def _number(x):
    return type(x) in (int, float) and -sys.float_info.max <= x <= sys.float_info.max


def _id(name):
    _check(isinstance(name, str) and 1 <= len(name) <= 128 and name.isascii() and name.isprintable())
    return name


def _validate(row):
    _check(isinstance(row, dict) and set(row) == {"id", "evidence"})
    _id(row["id"])
    e = row["evidence"]
    fields = {"views", "wrist_size", "image_ages", "estimated_xyz_mm", "peak"}
    _check(isinstance(e, dict) and set(e) in (fields, fields | {"lead_ticks"}))
    if "lead_ticks" in e:
        _check(type(e["lead_ticks"]) is int and 1 <= e["lead_ticks"] <= 72)
    _check(type(e["wrist_size"]) is int and e["wrist_size"] == _SIZE)
    _check(isinstance(e["views"], list) and len(e["views"]) == 2)
    for image in e["views"]:
        _check(isinstance(image, str))
        pixels = base64.b64decode(image, validate=True)
        _check(len(pixels) == _SIZE * _SIZE and base64.b64encode(pixels).decode() == image)
    ages = e["image_ages"]
    _check(isinstance(ages, list) and len(ages) == 2 and all(type(a) is int for a in ages))
    _check(0 <= ages[1] <= ages[0] <= 1600)
    xyz = e["estimated_xyz_mm"]
    _check(isinstance(xyz, list) and len(xyz) == 3 and all(_number(x) and abs(x) <= 5000 for x in xyz))
    peak = e["peak"]
    _check(peak is None or (_number(peak) and peak >= 0))
    return row


def request(request_id, obs, *, lead_ticks=0):
    """Project a Panda Cup or its dict onto a fixed pre-decision input allowlist."""
    def field(name):
        return obs[name] if isinstance(obs, dict) else getattr(obs, name)

    _check(field("robot") == "panda")
    xyz = field("estimated_mm")
    _check(isinstance(xyz, (tuple, list)) and all(_number(x) for x in xyz))
    # Match cup_infer's coordinate precision. Use capture ages and the uncensored
    # window peak even when the older cached prompt would have clipped at six.
    _check(type(lead_ticks) is int and 0 <= lead_ticks <= 72)
    evidence = dict(views=list(field("wrist_rgb332")), wrist_size=field("size"),
                    image_ages=list(field("wrist_age")), estimated_xyz_mm=[round(float(x), 1) for x in xyz],
                    peak=field("ratio"))
    if lead_ticks:
        evidence["lead_ticks"] = lead_ticks
    return _validate(dict(id=request_id, evidence=evidence))


def _distinct(pairs):
    row = dict(pairs)
    _check(len(row) == len(pairs))
    return row


def _file_sha(path):
    h = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _ms(start):
    return round((perf_counter() - start) * 1000, 3)


def _approach(text, lead):
    arrived = "The arm has just arrived over the old cup location. Gripper open, before descent."
    if text.count(arrived) != 1:
        raise ValueError("Check the timing clause in cup_infer.text_for")
    unit = "tick" if lead == 1 else "ticks"
    return text.replace(arrived, "The arm is approaching the old cup location. "
                        f"Decide before descent in {lead} control {unit}. Gripper open.")


def _forward(net, proc, e, mode, orders):
    """Evaluate one menu or both. In a shared call only pair latency is measurable."""
    from playground.cup_infer import decode, text_for

    start = perf_counter()
    texts, menus = zip(*(text_for(proc, e, mode, rev) for rev in orders))
    if "lead_ticks" in e:
        texts = [_approach(t, e["lead_ticks"]) for t in texts]
    count = len(texts)
    images = [decode(x, e["wrist_size"]) for x in e["views"]]
    tokens = [proc.tokenizer.encode(" " + k, add_special_tokens=False) for k in "AB"]
    if any(len(v) != 1 for v in tokens):
        raise ValueError("Expected one token per letter")
    batch = proc(text=list(texts), images=images * count, padding=True, return_tensors="pt")
    if (len(batch.image_grid_thw) != 2 * count or batch.input_ids.shape[1] > 1536
            or batch.input_ids.shape[0] != count or not batch.attention_mask[:, -1].all()):
        raise ValueError("Unexpected prompt batch")
    lengths = batch.attention_mask.sum(-1).tolist()
    logits = net(**batch.to("cuda"), use_cache=False, logits_to_keep=1).logits[:, -1].float()
    letters = logits[:, [item[0] for item in tokens]]
    masses = (letters.logsumexp(-1) - logits.logsumexp(-1)).exp().tolist()
    scores = letters.softmax(-1).tolist()
    ms = _ms(start) if count == 1 else None
    return [dict(tool=menu[int(s[1] > s[0])], scores=dict(zip(menu, s)), mass=mass,
                 tokens=n, ms=ms, prompt_sha=sha256(t.encode()).hexdigest())
            for menu, s, mass, n, t in zip(menus, scores, masses, lengths, texts)]


class _Busy(RuntimeError):
    pass


class _Worker:
    def __init__(self, model, batch, warmup):
        start = perf_counter()
        if not model.is_dir() or not (model / "model.safetensors").is_file():
            raise FileNotFoundError("Missing local model")
        visible = os.environ.get("CUDA_VISIBLE_DEVICES", "")
        if not visible or "," in visible:
            raise ValueError("Set CUDA_VISIBLE_DEVICES to one device")
        os.environ.update(HF_HUB_OFFLINE="1", HF_HUB_DISABLE_IMPLICIT_TOKEN="1",
                          HF_HUB_DISABLE_PROGRESS_BARS="1", HF_HUB_DISABLE_TELEMETRY="1",
                          TOKENIZERS_PARALLELISM="false")
        import torch
        from playground import cup_infer

        if torch.cuda.device_count() != 1 or not torch.cuda.is_bf16_supported():
            raise RuntimeError("Expected one BF16 device")
        gib = 2**30
        free, total = torch.cuda.mem_get_info()
        if free < 19 * gib:
            raise _Busy("Need 19 GiB available")
        torch.cuda.set_per_process_memory_fraction(min(1., 16 * gib / total))
        self.batch = batch
        self.model_sha = _file_sha(model / "model.safetensors")
        components = ("chat_template.jinja", "config.json", "generation_config.json",
                      "processor_config.json", "tokenizer.json", "tokenizer_config.json")
        files = {name: _file_sha(model / name) for name in components if (model / name).is_file()}
        if torch.cuda.mem_get_info()[0] < 19 * gib:
            raise _Busy("GPU memory changed during verification")
        self.proc = cup_infer.AutoProcessor.from_pretrained(
            str(model), local_files_only=True, trust_remote_code=False)
        self.proc.tokenizer.padding_side = "left"
        self.net = cup_infer.Qwen3_5ForConditionalGeneration.from_pretrained(
            str(model), local_files_only=True, trust_remote_code=False, dtype=torch.bfloat16,
            device_map={"": 0}, use_safetensors=True, attn_implementation="sdpa").eval().requires_grad_(False)
        torch.cuda.synchronize()
        load_ms = _ms(start)
        t = perf_counter()
        for _ in range(warmup):
            self.run(dict(views=[base64.b64encode(bytes(_SIZE**2)).decode()] * 2,
                          wrist_size=_SIZE, image_ages=[51, 27], estimated_xyz_mm=[550., 0., 70.],
                          peak=1.0))
        self.ready = dict(status="ready", model_sha256=self.model_sha, files=files,
                          prompt_code_sha256=_file_sha(Path(cup_infer.__file__)),
                          worker_sha256=_file_sha(Path(__file__)), load_ms=load_ms,
                          warmup=warmup, warmup_ms=_ms(t), batch=batch,
                          parameters=sum(p.numel() for p in self.net.parameters()),
                          device=torch.cuda.get_device_name(0), **self.memory())

    @staticmethod
    def memory():
        import torch
        return dict(peak_mib=round(torch.cuda.max_memory_allocated() / 2**20, 2),
                    peak_reserved_mib=round(torch.cuda.max_memory_reserved() / 2**20, 2))

    def run(self, evidence):
        import torch
        from playground.cup_infer import decide

        start = perf_counter()
        mode = "blind" if evidence["peak"] is None else "jepa"
        with torch.inference_mode():
            batches = ((False, True),) if self.batch else ((False,), (True,))
            runs = [r for orders in batches for r in _forward(self.net, self.proc, evidence, mode, orders)]
        torch.cuda.synchronize()
        elapsed = _ms(start)
        for vote in runs:
            scores = vote["scores"]
            if (not math.isclose(sum(scores.values()), 1.0, abs_tol=1e-5)
                    or not all(0 <= v <= 1 for v in scores.values())
                    or not 0 <= vote["mass"] <= 1.00001):
                raise RuntimeError("Invalid model scores")
        return dict(**decide(*runs), status="ok", model_sha256=self.model_sha,
                    digest=digest(evidence), mode=mode, lead_ticks=evidence.get("lead_ticks", 0),
                    batch=self.batch, runs=runs,
                    ms=elapsed, **self.memory())


def _emit(out, response):
    print(json.dumps(response, separators=(",", ":"), allow_nan=False), file=out, flush=True)


def _serve(worker, stream, out):
    _emit(out, worker.ready)
    while raw := stream.readline(_MAX_BYTES + 1):
        name = None
        try:
            if len(raw) > _MAX_BYTES:
                while raw and not raw.endswith(b"\n"):
                    raw = stream.readline(_MAX_BYTES + 1)
                raise ValueError("Line too long")
            row = json.loads(raw.decode("utf-8"), object_pairs_hook=_distinct)
            if isinstance(row, dict):
                name = _id(row.get("id"))
            evidence = _validate(row)["evidence"]
        except (ValueError, OverflowError, RecursionError):
            _emit(out, dict(status="invalid", id=name))
            continue
        try:
            result = worker.run(evidence)
        except Exception as exc:
            _emit(out, dict(status="failed", id=name, cause=type(exc).__name__))
            return 1
        _emit(out, dict(id=name, **result))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True, type=Path, help="Local Fast-RUA checkpoint directory")
    parser.add_argument("--batch", action="store_true", help="Evaluate both menu orders together")
    parser.add_argument("--warmup", type=int, choices=range(11), default=1, help="Synthetic votes before ready")
    args = parser.parse_args(argv)
    out = sys.stdout
    try:
        with redirect_stdout(sys.stderr):
            try:
                worker = _Worker(args.model, args.batch, args.warmup)
            except Exception as exc:
                _emit(out, dict(status="busy" if isinstance(exc, _Busy) else "unavailable",
                                cause=type(exc).__name__))
                return 1
            return _serve(worker, sys.stdin.buffer, out)
    except BrokenPipeError:
        return 1


if __name__ == "__main__":
    sys.exit(main())
