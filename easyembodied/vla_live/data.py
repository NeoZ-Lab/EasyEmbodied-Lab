"""Verified observations and the small public request schema. Author ZZH."""
from __future__ import annotations

from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
from statistics import mean
import unicodedata

HERE = Path(__file__).resolve().parent
PANEL = "86d4dc534abf2167103c9a6b671349f44b4a9fb79831f142f6172d79b2482a4b"
SUITES = ("libero_spatial", "libero_object", "libero_goal", "libero_10")
TICKS = (0, 30, 60)
MASKS = ("none", "front", "wrist", "both")
WINDOWS = {"first": (0, 1), "tenth": (9, 10), "prefix10": (0, 10), "full50": (0, 50)}
MAX_TEXT = 160
CAMERAS = ("observation.images.image", "observation.images.image2")


def digest(obj):
    return sha256(json.dumps(obj, ensure_ascii=False, allow_nan=False, sort_keys=True,
                             separators=(",", ":")).encode()).hexdigest()


def validate(params):
    if type(params) is not dict or set(params) - {"frame", "mask", "instruction"}:
        raise ValueError("Only frame, mask and instruction are accepted")
    index = params.get("frame")
    mask = params.get("mask", "none")
    if type(index) is not int or not 0 <= index < 24:
        raise ValueError("Frame must be an integer from 0 to 23")
    if type(mask) is not str or mask not in MASKS:
        raise ValueError("Choose none, front, wrist or both")
    out = dict(frame=index, mask=mask)
    if "instruction" in params:
        text = params["instruction"]
        if type(text) is not str or len(text) > MAX_TEXT:
            raise ValueError("Use at most 160 characters of plain text")
        text = unicodedata.normalize("NFKC", text)
        punctuation = " .,!?'’‘“”()-–—、。"
        if len(text) > MAX_TEXT or any(c not in punctuation and unicodedata.category(c)[0] not in "LMN" for c in text):
            raise ValueError("Use a single line of plain language with simple punctuation")
        out["instruction"] = text.strip()
    return out


def require(test, message):
    if not test:
        raise RuntimeError(message)


def observations(root):
    """Read only whitelisted case names. Never accept a filename from a client or a manifest."""
    folder = Path(root) / "panel"
    records = json.loads((folder / "complete.json").read_bytes())["episodes"]
    require(digest(records) == PANEL, "Expected the verified 24-frame LIBERO panel")
    frames = []
    for suite in SUITES:
        for reset in (4, 5):
            case = f"{suite}-0-r{reset}"
            name = f"capture-{case}-k10.json"
            item = json.loads((folder / name).read_bytes())
            require(digest(item) == records[name], "Unexpected LIBERO record")
            baseline = item["prefix"]
            for tick in TICKS:
                frame = baseline["frames"][tick]
                pngs = []
                for key in ("image", "image2"):
                    image = f"{case}-{tick}-{key}.png"
                    pixels = (folder / image).read_bytes()
                    require(sha256(pixels).hexdigest() == item["shots"][str(tick)]["png"][image],
                            "Unexpected camera file")
                    pngs.append(pixels)
                frames.append(dict(frame=len(frames), case=case, suite=suite, reset=reset, tick=tick,
                                   instruction=baseline["instruction"], seed=frame["noise_seed"],
                                   image_sha256=frame["image_sha256"], pngs=pngs, state=frame["state"]))
    return frames


def metrics(a, b):
    for block in (a, b):
        require(len(block) == 50 and all(len(row) == 7 and all(isfinite(x) for x in row) for row in block),
                "Expected 50 finite seven-dimensional predictions")
    values = {}
    for key, (start, end) in WINDOWS.items():
        rows = list(zip(a[start:end], b[start:end], strict=True))
        axes = [mean(abs(x[k] - y[k]) for x, y in rows) for k in range(7)]
        flips = sum((x[6] > 0) != (y[6] > 0) for x, y in rows)
        values[key] = dict(mae=mean(axes), arm_mae=mean(axes[:6]), axis_mae=axes, flips=flips,
                           flip=flips / len(rows), count=len(rows))
    return values
