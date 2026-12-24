"""Fixed input contrasts and cohort for the open-loop diagnostic. Author ZZH."""
from hashlib import sha256
from pathlib import Path

from ..vla_study.protocol import HORIZONS, PINS, digest, trial

HERE = Path(__file__).resolve().parent
TICKS = (0, 30, 60)
CONTROL = "replay"
NOISE = ("noise_1", "noise_2", "noise_3")
VARIANTS = (CONTROL, "no_text", "swap_text", "front_black", "wrist_black", "both_black", *NOISE)
BANDS = {"first": (0, 1), "tenth": (9, 10), "prefix10": (0, 10), "full50": (0, 50)}
PROMPTS = {
    "libero_spatial": "pick up the black bowl between the plate and the ramekin and place it on the plate",
    "libero_object": "pick up the alphabet soup and place it in the basket",
    "libero_goal": "open the middle drawer of the cabinet",
    "libero_10": "put both the alphabet soup and the tomato sauce in the basket",
}
BLACK = sha256(bytes(256 * 256 * 3)).hexdigest()


def instruction(suite, variant):
    if variant == "no_text":
        return ""
    if variant == "swap_text":
        suites = tuple(HORIZONS)
        return PROMPTS[suites[(suites.index(suite) + 1) % len(suites)]]
    return PROMPTS[suite]


def masks(variant):
    return [variant in ("front_black", "both_black"), variant in ("wrist_black", "both_black")]


def seed(spec, tick, variant):
    delta = 1000000 * (NOISE.index(variant) + 1) if variant in NOISE else 0
    return spec["noise_base"] + tick + delta


def plan(smoke=False):
    runs = []
    for suite in HORIZONS:
        for reset in (4, 5):
            spec = trial(suite, reset, 10, "capture")
            spec["limit"] = 61
            runs.append(spec)
    if smoke:
        runs = [dict(trial("libero_spatial", 6, 10, "check"), limit=1)]
    return dict(schema=1, scope="smoke" if smoke else "open_loop", runs=runs,
                ticks=[0] if smoke else list(TICKS), variants=list(VARIANTS), prompts=PROMPTS,
                bands={k: list(v) for k, v in BANDS.items()}, pins_sha256=digest(PINS),
                primary="Mean absolute difference across all seven postprocessed components in commands 1-10",
                gripper="Fraction of command indices whose gripper sign class (>0 vs <=0) switches",
                weighting="Average noise-only draws within frame, then frames within start, then starts",
                noise_deltas=[1000000, 2000000, 3000000],
                control_hz=20, cameras=["agentview_image", "robot0_eye_in_hand_image"],
                horizon=50, execute=10, denoising=10, mask="all RGB pixels zero, camera still present")
