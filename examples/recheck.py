"""Change the threshold, then compare the same episodes again. Author ZZH."""

PORTS = ("grasp.choice", "cup.check")
REQUIRES = ("ratio",)
HZ = None  # One decision at the task boundary.


def choose(obs):
    if obs.robot == "panda":
        return "inspect" if obs.ratio > 1.0 else "reuse"
    if obs.offset_mm is None or abs(obs.offset_mm) > 42 or obs.gap_mm < 55:
        return "align"
    return "hold" if obs.gap_mm > 83 else "lift"
