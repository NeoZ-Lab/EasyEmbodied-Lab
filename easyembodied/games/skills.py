"""RUA-style, typed skill calls shared by models, people and local competitors."""
from __future__ import annotations

from dataclasses import dataclass
import math


@dataclass(frozen=True)
class Skill:
    route: str
    driver: str = "slam"
    boost: bool = False

    def label(self):
        return self.route if self.route == "hold" else (
            f"{self.route}/{self.driver}" + ("+boost" if self.boost else ""))


HOLD = Skill("hold")
BOTS = ("pilot", "scout", "rival", "surfer")


def menu(obs):
    return tuple(Skill(route, driver, burst) for burst in ([False, True] if obs["boost"] else [False])
                 for driver in ("slam", "vla") for route in obs["routes"]) + (HOLD,)


def bot(name, obs, choices):
    """Reference racers see exactly the same public observations as the API models."""
    kind = obs["stage"]
    routes = obs["routes"]
    target = routes[0]
    if len(routes) > 1:
        if kind == "wave":
            # Estimate which side will be clear when we arrive using the visible clock.
            eta = max(0, obs["distance"]) / (.78 if name == "surfer" and obs["boost"] else .52)
            omega = math.tau / obs["period"]
            offset = obs["bar_y"] * math.cos(omega * eta) + obs["bar_v"] / omega * math.sin(omega * eta)
            target = "left" if offset <= 0 else "right"
        elif kind == "bridge":
            inner = obs["moving"]
            outer = "right" if inner == "left" else "left"
            target = inner if name == "scout" else outer
            if name == "surfer":
                target = "left" if obs["y"] >= 0 else "right"
        elif kind in ("rotor", "pendulum"):
            direction = "left" if obs["tip_y"] < 0 else "right"
            target = ("rush_" if name == "surfer" else "") + direction
        elif kind == "cargo":
            target = "haul_left" if name in ("pilot", "surfer") else "haul_right"
        elif kind == "code":
            target = "left_first" if obs["order"] == "LR" else "right_first"
        elif kind == "fork":
            # One driver favours the narrow side. Another avoids crossing the deck.
            if name == "surfer":
                target = "left" if obs["y"] >= 0 else "right"
            else:
                target = "left" if (obs["island_y"] > 0) == (name == "scout") else "right"
        elif kind == "gate":
            if name == "rival" and (obs["distance"] > 1.1 or obs["stall_s"] < 3):
                target = "draft"
        elif kind in ("button", "lever", "dual"):
            target = routes[int(name in ("scout", "rival"))]
    driver = "vla" if name in ("scout", "rival") else "slam"
    now = (name == "surfer" or (name == "scout" and kind == "fork") or
           (name == "pilot" and obs["remaining"] <= 3.6) or
           (name == "rival" and (obs.get("open") or obs["remaining"] <= 3.2)))
    return choices.index(Skill(target, driver, bool(obs["boost"] and now)))
