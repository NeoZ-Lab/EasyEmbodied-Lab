"""Load a local piano policy with PIANO_BC_MODEL pointing at a selected directory. Author ZZH."""
import os

from easyembodied.pianobc.policy import Policy

PORTS = ("key.intent5",)
HZ = 25
REQUIRES = ("tick", "current", "next_key", "phase", "step", "angle_rad",
            "speed_rad_s", "finger_rad", "previous")

if not os.environ.get("PIANO_BC_MODEL"):
    raise ValueError("Set PIANO_BC_MODEL to a trained policy directory. See docs/pianobc.md.")
policy = Policy(os.environ["PIANO_BC_MODEL"])
MODEL_SHA256 = policy.sha256
reset = policy.reset
choose = policy.choose
