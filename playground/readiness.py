"""One-variable probe policy. Only the age of the last valid range reading is exposed."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import json
import numpy as np

from .common import POLICIES

FIRST=37
EXTRA=21
MISSING=FIRST+1
FILE=POLICIES/"probe-age-v1.json"

@dataclass(frozen=True)
class Course:
    # Only the simulator and range electronics use this schedule, never the selector.
    x:float
    y:float
    trigger:float
    initial:int
    flip:int
    blank:int
    back:int


def generate(seed,far=False):
    """A new gate layout, closure schedule and packet dropout per episode."""
    rng=np.random.default_rng(811241+seed)
    x=rng.uniform(2.7,3.0)
    if far:x=rng.choice([rng.uniform(2.58,2.695),rng.uniform(3.005,3.13)])
    center=rng.uniform(-.067,.067)
    trigger=rng.uniform(.633,.881)
    initial=int(rng.choice([-1,1]))
    flip=int(rng.integers(22,30)) if rng.random()<.48 else -1
    blank=int(rng.integers(15,36)) if rng.random()<.72 else 9999
    back=blank+int(rng.integers(8,35))
    return Course(float(x),float(center),float(trigger),initial,flip,blank,min(53,back))


@lru_cache(maxsize=1)
def checkpoint():
    if not FILE.exists():return {}
    spec=json.loads(FILE.read_text())
    if spec["feature"]!="age_frames" or spec["extra"]!=EXTRA:raise RuntimeError("probe policy mismatch")
    return spec["policies"]


def should_probe(mode,age):
    if mode=="double":return True
    if mode=="ageguard":return age>=5
    if mode not in ("source","target"):return False
    threshold=checkpoint().get(mode,{}).get("threshold")
    if threshold is None:raise ValueError("missing probe weights")
    return age>=threshold
