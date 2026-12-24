"""Offline CPU worker. Read bounded JSON messages on stdin. Author ZZH."""
from __future__ import annotations

from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import sys
from time import perf_counter


def _offline(event, args):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.bind", "socket.sendto", "socket.sendmsg"}:
        raise PermissionError("This worker is offline")


def snapshots(root, pins):
    hub = root.parent.parent / "cache/huggingface/hub"
    paths = {}
    for kind in ("model", "processor"):
        pin = pins[kind]
        folder = hub / ("models--" + pin["repo_id"].replace("/", "--")) / "snapshots" / pin["revision"]
        for name, expected in pin["files"].items():
            with (folder / name).open("rb") as source:
                h = sha256()
                for block in iter(lambda: source.read(2**20), b""):
                    h.update(block)
                if h.hexdigest() != expected:
                    raise RuntimeError("Wrong checkpoint component")
        paths[kind] = folder
    return paths


class Model:
    def __init__(self, root):
        from easyembodied.vla_live.data import HERE, observations, require
        self.frames = observations(root)
        pins = json.loads((HERE.parent / "libero_pins.json").read_bytes())
        paths = snapshots(root, pins)
        self.revision = pins["model"]["revision"]
        import torch
        require(torch.version.cuda is None and os.environ.get("CUDA_VISIBLE_DEVICES") == "", "CPU build required")
        torch.set_num_threads(2)
        torch.set_num_interop_threads(1)
        torch.use_deterministic_algorithms(True)
        from lerobot.configs import PreTrainedConfig
        from lerobot.policies.factory import make_pre_post_processors
        from lerobot.policies.smolvla.modeling_smolvla import SmolVLAPolicy

        model = paths["model"]
        cfg = PreTrainedConfig.from_pretrained(model, local_files_only=True)
        cfg.device = "cpu"
        cfg.load_vlm_weights = False
        cfg.vlm_model_name = str(paths["processor"])
        require((cfg.chunk_size, cfg.n_action_steps, cfg.num_steps) == (50, 10, 10)
                and not cfg.compile_model and not cfg.use_amp, "Wrong SmolVLA configuration")
        self.policy = SmolVLAPolicy.from_pretrained(model, config=cfg, local_files_only=True, strict=True)
        self.policy.eval()
        require(all(p.device.type == "cpu" for p in self.policy.parameters())
                and sum(x.numel() for x in self.policy.parameters()) == 450046176, "Wrong SmolVLA model")
        self.pre, self.post = make_pre_post_processors(
            policy_cfg=cfg, pretrained_path=str(model),
            preprocessor_overrides={"device_processor": {"device": "cpu"},
                                    "tokenizer_processor": {"tokenizer_name": str(paths["processor"])}})
        self.torch = torch

    def one(self, frame, instruction, mask, noise):
        from easyembodied.vla_live.data import CAMERAS, require
        from lerobot.utils.constants import OBS_LANGUAGE_ATTENTION_MASK, OBS_LANGUAGE_TOKENS
        from PIL import Image
        import numpy as np

        torch = self.torch
        start = perf_counter()
        self.policy.reset()
        self.pre.reset()
        self.post.reset()
        obs = {"task": [instruction], "observation.state": torch.tensor([frame["state"]], dtype=torch.float32)}
        for i, key in enumerate(CAMERAS):
            with Image.open(BytesIO(frame["pngs"][i])) as image:
                require(image.mode == "RGB" and image.size == (256, 256)
                        and sha256(image.tobytes()).hexdigest() == frame["image_sha256"][i], "Pixel mismatch")
                rgb = torch.from_numpy(np.array(image, copy=True)).permute(2, 0, 1).unsqueeze(0).float().div_(255)
            if mask in ("both", ("front", "wrist")[i]):
                rgb.zero_()
            obs[key] = rgb
        batch = self.pre(obs)
        require(batch.get("action") is None and all(not torch.is_tensor(x) or x.device.type == "cpu"
                                              for x in batch.values()), "Unexpected input")
        tokens = batch[OBS_LANGUAGE_TOKENS]
        attention = batch[OBS_LANGUAGE_ATTENTION_MASK]
        require(tokens.shape == attention.shape == (1, 48), "Unexpected tokenizer")
        begin = perf_counter()
        with torch.inference_mode():
            output = self.policy.predict_action_chunk(batch, noise=noise.clone())
            require(output.shape == (1, 50, 7) and output.device.type == "cpu", "Unexpected action block")
            generation_ms = (perf_counter() - begin) * 1000
            sent = self.post(output[0]).tolist()
        return dict(actions=sent, instruction=instruction, mask=mask, tokens=int(attention.sum().item()),
                    token_sha256=sha256(tokens.numpy().tobytes() + attention.numpy().tobytes()).hexdigest(),
                    generate_ms=generation_ms, pipeline_ms=(perf_counter() - start) * 1000)

    def run(self, params):
        from easyembodied.vla_live.data import PANEL, metrics, validate
        params = validate(params)
        frame = self.frames[params["frame"]]
        text = params.get("instruction", frame["instruction"])
        torch = self.torch
        generator = torch.Generator(device="cpu").manual_seed(frame["seed"])
        noise = torch.normal(0., 1., size=(1, 50, self.policy.config.max_action_dim), generator=generator,
                             device="cpu", dtype=torch.float32)
        a = self.one(frame, frame["instruction"], "none", noise)
        b = self.one(frame, text, params["mask"], noise)
        return dict(scope="live_cpu_open_loop", model="lerobot/smolvla_libero", revision=self.revision,
                    panel_sha256=PANEL, device="cpu", torch=str(torch.__version__), threads=torch.get_num_threads(),
                    frame=frame["frame"], case=frame["case"], tick=frame["tick"], seed=frame["seed"],
                    noise_sha256=sha256(noise.numpy().tobytes()).hexdigest(), image_sha256=frame["image_sha256"],
                    a=a, b=b, metrics=metrics(a["actions"], b["actions"]))


def main():
    # Keep native dependency output separate from the single JSON line returned per request.
    channel = os.fdopen(os.dup(sys.stdout.fileno()), "wb", buffering=0)
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    sys.addaudithook(_offline)
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    model = None
    for line in sys.stdin.buffer:
        if len(line) > 4096:
            raise ValueError("Message too large")
        params = json.loads(line)
        load_ms = 0.
        if model is None:
            start = perf_counter()
            model = Model(Path(sys.argv[1]))
            load_ms = (perf_counter() - start) * 1000
        result = model.run(params)
        result["load_ms"] = load_ms
        channel.write(json.dumps(result, allow_nan=False, separators=(",", ":")).encode() + b"\n")


if __name__ == "__main__":
    main()
