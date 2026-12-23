"""Choose actions from immutable pre-decision measurements only."""

from dataclasses import dataclass

MENUS = {"panda": ("reuse", "inspect"), "g1": ("lift", "hold", "align")}


@dataclass(frozen=True, slots=True)
class Ballot:
    order: tuple[str, ...]
    scores: tuple[float, ...]

    @property
    def choice(self) -> str:
        # Keep the first menu entry on an exact tie, including reversed menus.
        return self.order[self.scores.index(max(self.scores))]


@dataclass(frozen=True, slots=True)
class Observation:
    robot: str
    ratio: float
    gap_mm: float | None
    offset_mm: float | None
    with_jepa: tuple[Ballot, Ballot]
    without_jepa: tuple[Ballot, Ballot]


def geometry(obs: Observation) -> str:
    """Check G1 finger separation and signed cup offset in millimeters."""
    if obs.robot != "g1" or obs.gap_mm is None:
        raise ValueError("Geometry requires the G1 gripper")
    if obs.offset_mm is None or abs(obs.offset_mm) > 42 or obs.gap_mm < 55:
        return "align"
    return "hold" if obs.gap_mm > 83 else "lift"


def combine(obs: Observation, *, mode: str) -> tuple[str, str]:
    """Return the action and the reason for a two-order decision."""
    if mode not in ("mixed", "mask", "no_jepa"):
        raise ValueError(f"Unknown mode {mode}")
    use_gate = mode != "no_jepa"
    a, b = obs.with_jepa if mode == "mixed" else obs.without_jepa

    if obs.robot == "panda":
        if a.choice == b.choice:
            return a.choice, "agreed"
        if use_gate:
            return ("inspect" if obs.ratio > 1 else "reuse"), "fallback"
        return "reuse", "abstain"

    if use_gate and obs.ratio <= 1:
        return "lift", "quiet"
    check = geometry(obs)
    if a.choice != b.choice:
        return check, "disagree"
    if (a.choice == "lift" and check != "lift") or (a.choice == "hold" and check == "align"):
        return check, "veto"
    return a.choice, "agreed"


def references(obs: Observation) -> dict[str, str]:
    """Recompute the original controls and ablations from recorded scores."""
    menu = MENUS[obs.robot]
    first, retry = menu[0], menu[-1]
    actions = {
        "base": first,
        "always": retry,
        "jepa": retry if obs.ratio > 1 else first,
        "blind": obs.without_jepa[0].choice,
        "raw": obs.with_jepa[0].choice,
        "reverse": obs.with_jepa[1].choice,
    }
    for mode in ("mixed", "mask", "no_jepa"):
        actions[mode] = combine(obs, mode=mode)[0]
    if obs.robot == "g1":
        actions["geometry"] = geometry(obs)
    return actions
