"""Fast-RUA 4B SFT used as a closed-set visual tool selector, without a Python executor."""
import json
import os
import time

import numpy as np
from PIL import Image
import torch
from transformers import AutoProcessor, Qwen3_5ForConditionalGeneration

from paths import DATA

SYSTEM = """You control a Franka Panda in LIBERO. The base policy needs help with one short recovery.
Use the task, both current images and the robot history. Agentview comes first, then the hand camera.
The state is end-effector xyz in metres, axis-angle, then the two finger joints in metres.
The action is xyz and rotation delta followed by gripper (+1 closes, -1 opens).
The first six action values are normalized. Tool targets are absolute world xyz in metres.
Preserve a secure grasp. Even a 4 mm gap can hold a thin edge. If the jaws opened against
a close command, hold still and finish closing them before lifting. For an empty grasp,
retreat with open fingers before another approach. For a sideways disturbance, re-center
the arm without dropping the object. If the
policy is already doing well, return control. Choose a single permitted tool for the current
scene. Respond with its capital letter only."""


def build_prompt(processor, request):
    choices = request["choices"]
    observations = {k: request[k] for k in ("instruction", "history", "state", "phase",
                                             "evidence", "remaining", "calls_left", "previous")}
    prompt = ("Robot observations and task\n" + json.dumps(observations, ensure_ascii=False) +
              "\nAvailable tools for this observation\n" +
              "\n".join(f"{v['letter']}. {v['tool']} - {v['description']}, "
                        f"target={v['target']} ({v['steps']} steps)" for v in choices) +
              "\nSelect the most useful safe intervention. Answer with one letter.")
    chat = [{"role": "system", "content": SYSTEM},
            {"role": "user", "content": [{"type": "text", "text": "Current agentview:"},
                                         {"type": "image"},
                                         {"type": "text", "text": "Current wrist view:"},
                                         {"type": "image"}, {"type": "text", "text": prompt}]}]
    text = processor.apply_chat_template(chat, tokenize=False, add_generation_prompt=True, enable_thinking=False)
    return text + "I select tool", [v["letter"] for v in choices]


class Rua:
    def __init__(self):
        path = DATA/"models/rua"
        self.processor = AutoProcessor.from_pretrained(path, local_files_only=True, trust_remote_code=False)
        stream = os.getenv("EMBODIED_MEMORY_PROFILE") == "a800-stream"
        self.model = Qwen3_5ForConditionalGeneration.from_pretrained(
            path, local_files_only=True, dtype=torch.bfloat16, device_map={"": "cpu" if stream else 0},
            use_safetensors=True, attn_implementation="sdpa").eval().requires_grad_(False)
        self.info = dict(model="Fast-RUA-4B-SFT", parameters=sum(p.numel() for p in self.model.parameters()),
                         dtype="bfloat16", decoding="constrained-next-token", tool_protocol="libero-v3")
        if stream:
            from inference.stage_weights import install
            self.info.update(install(self.model))
        # Pay CUDA and multimodal processor initialization once at service startup.
        # No trial observations or prompts are used, and use_cache=False on every call.
        start = time.monotonic()
        dummy = np.zeros((256, 256, 3), np.uint8)
        warm, _ = self(dict(instruction="Observe the table", history=[], state=[0.] * 8,
                            phase="observe", evidence={}, remaining=20, calls_left=1,
                            previous=None, choices=[dict(letter="A", tool="handback",
                            description="return control", target=[0., 0., 1.], steps=0)]),
                       dict(front=dummy, wrist=dummy))
        self.info.update(warmup_ms=round(1000*(time.monotonic()-start), 2),
                         warmup_mib=warm["peak_mib"])

    @torch.inference_mode()
    def __call__(self, request, arrays):
        prompt, letters = build_prompt(self.processor, request)
        ids = [self.processor.tokenizer.encode(" "+s, add_special_tokens=False) for s in letters]
        if not all(len(i) == 1 for i in ids) or len(set(letters)) != len(letters):
            raise ValueError("Tool choices must be unique single tokens")
        images = [Image.fromarray(arrays[k]) for k in ("front", "wrist")]
        batch = self.processor(text=[prompt], images=images, return_tensors="pt")
        if batch["image_grid_thw"].shape[0] != 2 or batch["input_ids"].shape[1] > 4096:
            raise ValueError("Invalid multimodal input")
        batch = batch.to("cuda")
        logits = self.model(**batch, use_cache=False, logits_to_keep=1).logits[0, -1].float()
        subset = logits[[i[0] for i in ids]]
        scores = subset.softmax(-1).cpu().tolist()
        choice = letters[scores.index(max(scores))]
        return dict(choice=choice, scores=dict(zip(letters, scores)),
                    allowed_mass=float(torch.exp(subset.logsumexp(0)-logits.logsumexp(0)).item()),
                    input_tokens=int(batch.input_ids.shape[1]),
                    peak_mib=round(torch.cuda.max_memory_allocated()/1024**2)), {}
