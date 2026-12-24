"""Actuator disturbances, deterministic action sampling and bounded recovery tools."""
from dataclasses import dataclass
import hashlib

import numpy as np

# On this simulated Panda a thin bowl can be in contact at a 4 mm opening.
# A free closing sweep takes 15 steps to reach 2.35 mm. In the uncertain
# region preserve the commanded grip, even if the visual model asks to retry.
EMPTY_JAWS = .0025


@dataclass(frozen=True)
class Disturbance:
    kind: str
    start: int
    length: int
    magnitude: float

    def active(self, t):
        return self.start <= t < self.start + self.length

    def actuate(self, t, command, decoy=None):
        """Applied after the policy. The supervisor only sees the submitted command."""
        a = np.array(command, dtype=np.float64, copy=True)
        label = None
        if self.active(t) and self.kind in ("shift", "slip", "stall"):
            label = self.kind
            if label == "shift":
                a[1] += self.magnitude
            elif label == "slip":
                a[6] = -1.
            else:
                a[:6] = 0.
        if self.active(t) and self.kind == "decoy":
            a = np.asarray(decoy, dtype=np.float64)
            if a.shape != (7,) or not np.isfinite(a).all():
                raise ValueError("Missing counterfactual action from the decoy policy")
            label = "decoy"
        return np.clip(a, -1., 1.), label

    def sense(self, obs):
        if self.kind != "occlude" or not self.active(obs["step"]):
            return obs, None
        front = obs["front"].copy()
        size = len(front)
        front[size//5:4*size//5, size//5:4*size//5] = 80
        return dict(obs, front=front), "occlude"


def sampling_key(trial, step, candidate=0):
    # Stable across reruns and branches. Extra draws cannot shift the common stream.
    key = f"libero-v1/{trial}/{step}/{candidate}".encode()
    return int.from_bytes(hashlib.blake2s(key, digest_size=4).digest(), "little")


def array_hash(array):
    return hashlib.sha256(np.ascontiguousarray(array).tobytes()).hexdigest()


def overlap(new, previous):
    if previous is None:
        return None
    gap = np.asarray(new[:5]) - np.asarray(previous[5:10])
    # Compare executable trajectories, including the sign of the gripper.
    return float(np.sqrt(np.mean(gap[:, :6]**2)) + .15*np.mean(np.abs(gap[:, 6])))


def choose_block(blocks, previous):
    if len(blocks) != 4 or any(b.shape != (10, 7) or not np.isfinite(b).all() for b in blocks):
        raise ValueError("Four finite action candidates required")
    distances = [overlap(b, previous) for b in blocks]
    # Stable ties go to the original block. Without an older plan keep it.
    idx = 0 if previous is None else int(np.argmin(distances))
    return idx, distances


def rounded(a):
    return np.round(np.asarray(a, dtype=np.float64), 5).tolist()


def phase(state, actions):
    if np.mean(actions[:5, 6]) > 0:
        return "合爪搬运" if abs(state[6]-state[7]) < .065 else "准备抓取"
    if np.mean(actions[:5, 2]) < -.08:
        return "下降接近"
    return "开爪移动"


def tool_options(state, previous_grip, correction, remaining, previous=None, history=()):
    """Generate reachable, bounded alternatives from proprioception and command tracking only."""
    pos = np.asarray(state[:3], dtype=np.float64)
    correction = np.asarray(correction, dtype=np.float64)
    if pos.shape != (3,) or correction.shape != (3,) or not np.isfinite([pos, correction]).all():
        raise ValueError("Invalid tool position")
    grip = 1. if previous_grip > 0 else -1.
    span = abs(state[6]-state[7])
    candidates = []

    def add(tool, desc, delta, fingers, steps):
        if remaining < steps:
            return
        delta = np.asarray(delta, dtype=np.float64)
        if np.linalg.norm(delta) > .115:
            raise ValueError("Requested tool translation exceeds 115 mm")
        target = pos + delta
        if steps and not (np.all(target >= [-.50, -.46, .875]) and np.all(target <= [.40, .46, 1.40])):
            return
        candidates.append(dict(letter=chr(65+len(candidates)), tool=tool, description=desc,
                               steps=steps, target=rounded(target), grip=fingers,
                               coordinate_frame="world", unit="m"))

    # A measured increase under a sustained close command can precede a fully
    # open grasp. Avoid lifting the wrist at this point. Offer the last contact
    # pose (bounded in distance and depth) alongside closing in place.
    loss = False
    if grip > 0 and history and previous is None:
        last = history[-1]
        old = np.asarray(last["state"])
        commanded = np.asarray(last["command"])
        prior_gap = abs(old[6]-old[7])
        loss = bool(np.all(commanded[:, 6] > 0) and span > prior_gap + .010)
        if loss:
            delta = old[:3] - pos
            delta[2] = np.clip(delta[2], -.030, .003)
            distance = np.linalg.norm(delta)
            if .003 <= distance <= .070:
                add("regrip", "return to the last grasp waypoint while closing the fingers",
                    delta, 1., 20)
    if grip > 0 and (span > .030 or loss) and previous not in ("close", "regrip"):
        add("close", "hold still and restore the commanded grasp as the fingers close", [0, 0, 0], 1., 15)
    if (grip < 0 or span < EMPTY_JAWS) and previous != "retry_grasp":
        add("retry_grasp", "open the fingers and retreat upwards for a fresh approach",
            [0, 0, .065], -1., 15)
    if not loss and np.linalg.norm(correction[:2]) > .006 and previous is None:
        xy = correction[:2] * min(1., .085 / np.linalg.norm(correction[:2]))
        add("move", "restore the interrupted lateral waypoint, preserve gripper",
            [xy[0], xy[1], .012], grip, 15)
    if not loss and previous not in ("inspect", "regrip", "close"):
        add("inspect", "lift a little to inspect or clear a contact, preserve gripper",
            [0, 0, .025], grip, 10)
    if grip < 0 and span < .045:
        add("release", "finish an already requested release in place", [0, 0, 0], -1., 10)
    add("handback", "return control and replan from the current view", [0, 0, 0], grip, 0)
    return candidates


def reversed_options(choices):
    """Keep the label sequence fixed, while reversing the underlying actions."""
    return [dict(b,letter=a["letter"]) for a,b in zip(choices,reversed(choices))]


def select_tool(client, choices, obs, instruction, history, stage, evidence, remaining, calls, previous):
    """Only the letter is generated. The policy cannot provide code or arbitrary positions."""
    request = dict(instruction=instruction, history=history[-3:], state=rounded(obs["state"]),
                   phase=stage, evidence=evidence, remaining=remaining, calls_left=calls,
                   previous=previous, choices=choices)
    response, _ = client.request({k: obs[k] for k in ("front", "wrist")}, timeout=10, **request)
    options = {v["letter"]: v for v in choices}
    if response["choice"] not in options or set(response["scores"]) != set(options):
        raise ValueError("Unavailable recovery tool")
    scores = list(response["scores"].values())
    if not np.isfinite(scores).all() or min(scores) < 0 or abs(sum(scores)-1) > 1e-4:
        raise ValueError("Invalid recovery scores")
    return options[response["choice"]], dict(response, options=choices)


def execute_tool(tool, state):
    """A bounded Cartesian servo. No simulated objects, predicates, or resets are accessible."""
    if tool["tool"] not in ("inspect", "retry_grasp", "move", "close", "release", "regrip"):
        raise ValueError("Unknown motion tool")
    delta = np.asarray(tool["target"]) - np.asarray(state[:3])
    if delta.shape != (3,) or not np.isfinite(delta).all() or tool["grip"] not in (-1., 1.):
        raise ValueError("Malformed tool command")
    move = delta * min(1., .024 / max(np.linalg.norm(delta), 1e-9)) / .05
    return np.concatenate([move, [0., 0., 0., tool["grip"]]])
