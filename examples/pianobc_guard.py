"""Apply a one-tick repeated-note release to a fixed local GRU. Author ZZH."""
import os

from easyembodied.pianobc.guard import ReleaseGuard

PORTS = ("key.intent5",)
HZ = 25
REQUIRES = ("tick", "current", "next_key", "phase", "step", "angle_rad",
            "speed_rad_s", "finger_rad", "previous")

if not os.environ.get("PIANO_BC_MODEL"):
    raise ValueError("Set PIANO_BC_MODEL to a trained GRU directory. See docs/pianobc.md.")
policy = ReleaseGuard(os.environ["PIANO_BC_MODEL"])
MODEL_SHA256 = policy.sha256
reset = policy.reset
choose = policy.choose
