"""G1 closed-loop decision interface. Policy functions receive no episode, condition or outcome."""
from functools import lru_cache
from hashlib import sha256
import json
from paths import DATA


STORE=DATA/"playground/study/finger"
CHOICES=("lift","hold","align")
LABELS={"lift":"直接抬手","hold":"停住夹紧 0.72 秒","align":"重新测量再夹"}
CACHE=DATA/"playground/policies/finger-advice.json"
ASSET=DATA/"playground/assets/finger-study.json"
VERSION=1


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def fingerprint(record):
    raw=json.dumps(record,sort_keys=True,separators=(",",":"),allow_nan=False)
    return sha256(raw.encode()).hexdigest()


def write(path,obj):
    temp=path.with_suffix(".tmp")
    temp.write_text(json.dumps(obj,ensure_ascii=False,separators=(",",":"),allow_nan=False))
    temp.replace(path)


@lru_cache(maxsize=1)
def votes():
    if not CACHE.exists():return {}
    payload=json.loads(CACHE.read_text())
    if payload["schema"]!=VERSION:raise RuntimeError("wrong advice version")
    return payload["rows"]


def decide(record,method,vote):
    """Accept a legal consensus on alerts. Without one, use calibrated mask geometry."""
    gap=record["gap"]
    alarm=record["ratio"]>1.
    error=record["offset"]
    width="align" if gap<55. else "hold" if gap>83. else "lift"
    geom="align" if error is None or abs(error)>42. else width
    if method in CHOICES:return method,"constant"
    if method=="gap":return width,"gap"
    if method=="geometry":return geom,"geometry"
    if method=="jepa":return "align" if alarm else "lift","watch"
    if method in ("blind","raw","reverse","fusion"):
        if not vote:raise ValueError("missing ballot")
        if method=="fusion":
            value=vote["with"]
            return (value["normal"],"agreed") if value["normal"]==value["reverse"] else ("lift","abstain")
        return vote["without" if method=="blind" else "with"]["reverse" if method=="reverse" else "normal"],"raw"
    if method!="flash":raise ValueError("unknown method")
    if not alarm:return "lift","quiet"
    if vote:
        a=vote["with"]
        if a["normal"]==a["reverse"] and a["normal"] in CHOICES:
            candidate=a["normal"]
            # Empty fingers cannot be fixed by waiting. Do not lift on a
            # mechanically implausible gap or visibly missing target.
            if ((candidate=="lift" and width!="lift") or
                    (candidate=="hold" and width=="align") or
                    (candidate!="align" and (error is None or abs(error)>42.))):
                return geom,"veto"
            return candidate,"agreed"
    return geom,"disagree" if vote else "uncached"
