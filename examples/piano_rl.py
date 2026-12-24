"""Use an exported sparse PPO actor with the frozen GRU-17 student. Author ZZH."""
import os

from easyembodied.piano_rl import Policy

PORTS = ("key.intent5",)
HZ = 25
REQUIRES = ("tick", "current", "next_key", "phase", "step", "angle_rad",
            "speed_rad_s", "finger_rad", "previous")

if not os.environ.get("PIANO_BC_MODEL") or not os.environ.get("PIANO_RL_ACTOR"):
    raise ValueError("Set PIANO_BC_MODEL and PIANO_RL_ACTOR. See docs/piano-rl.md.")
policy = Policy(os.environ["PIANO_BC_MODEL"], os.environ["PIANO_RL_ACTOR"])
MODEL_SHA256 = policy.sha256
reset = policy.reset
choose = policy.choose
