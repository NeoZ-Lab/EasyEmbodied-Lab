"""Frozen evidence-only tool lookup for the first pre-grasp decision.

A browser can select a policy, but cannot provide a decision or cache key. The
index contains no seed, disturbance label, future measurement or branch result.
"""
from functools import lru_cache
import hashlib
import json
from paths import DATA

ROOT=DATA/"playground"
CACHE=ROOT/"policies/cup-advice-v1.json"
STORE=ROOT/"qa/cup-choice"
VERSION=1
ACTIONS=("reuse","inspect")


def key(data):
    src=json.dumps(data,sort_keys=True,allow_nan=False,separators=(",",":")).encode()
    return hashlib.sha256(src).hexdigest()


def evidence(w):
    if not (w.monitor and w.est is not None and w.first_view and w.optic and
            w.first_view["kind"]==w.optic["kind"]=="cup" and len(w.monitor.recent)>=19):
        return None
    signals=list(w.monitor.recent)[-19:]
    return {"schema":VERSION, "views":[w.first_view["rgb"],w.optic["rgb"]],
            "wrist_size":w.optic["size"], "image_ages":[w.frame-a["tick"] for a in (w.first_view,w.optic)],
            "estimated_xyz_mm":[round(float(v*1000),1) for v in w.est],
            "scores":signals,"peak":max(signals)}


@lru_cache(maxsize=1)
def votes():
    if not CACHE.is_file():return {}
    obj=json.loads(CACHE.read_text())
    if obj["schema"]!=VERSION or obj.get("model")!="Fast-RUA-4B-SFT":return {}
    return obj["index"]


def lookup(w):
    data=evidence(w)
    digest=key(data) if data else ""
    proposal=votes().get(digest)
    if proposal and proposal.get("tool") in ACTIONS:
        return dict(digest=digest,tool=proposal["tool"],normal=proposal["normal"],
                    reverse=proposal["reverse"],peak=data["peak"],matched=True)
    return dict(digest=digest,tool="fallback",normal=(proposal or {}).get("normal"),
                reverse=(proposal or {}).get("reverse"),peak=data["peak"] if data else None,matched=bool(proposal))
