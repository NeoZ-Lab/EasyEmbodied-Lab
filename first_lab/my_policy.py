"""Edit this function, then run python -m first_lab from the project root."""

from .policy import Observation


def choose(obs: Observation) -> str:
    """Start with the simplest action. Try using obs.ratio or the two votes."""
    if obs.robot == "panda":
        return "reuse"  # or "inspect"
    return "lift"  # or "hold" or "align"
