"""Read source receipts from the pre-package layout without changing a stored run.

The migration table names the specific bytes on each side of the move. It only
applies to reading old reports. New experiments always record the current SHA-256.
"""
from __future__ import annotations

from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path

from . import CODE


@lru_cache(maxsize=1)
def _relocations():
    path = Path(__file__).with_name("relocations.json")
    return json.loads(path.read_text(encoding="utf-8"))["files"]


def matches_source(path, recorded):
    """Match identical bytes or the exact reviewed old/new pair for this file."""
    path = Path(path).resolve()
    current = sha256(path.read_bytes()).hexdigest()
    if current == recorded:
        return True
    if not path.is_relative_to(CODE):
        return False
    key = path.relative_to(CODE).as_posix()
    return _relocations().get(key) == {"before": recorded, "after": current}


def source_path(name):
    """Locate a source named by a repository-relative historical manifest."""
    key = Path(name)
    if not key.parts or key.is_absolute() or ".." in key.parts:
        raise ValueError("Expected a repository-relative source name")
    if key == Path("paths.py"):
        return CODE / "paths/__init__.py"
    if len(key.parts) == 1 and key.suffix == ".py":
        return CODE / "libero_lab" / key
    return CODE / key


def matches_sources(recorded, names):
    """A manifest with new paths must always match the current files exactly."""
    names = set(names)
    if not isinstance(recorded, dict) or not names:
        return False
    if recorded.keys() == names:
        return all(recorded[key] == sha256((CODE / key).read_bytes()).hexdigest() for key in names)
    legacy = {key.removeprefix("libero_lab/"): key for key in names}
    if recorded.keys() != legacy.keys() or len(legacy) != len(names):
        return False
    for old, new in legacy.items():
        current = sha256((CODE / new).read_bytes()).hexdigest()
        pair = _relocations().get(new)
        if pair is None:
            if recorded[old] != current:
                return False
        elif pair != {"before": recorded[old], "after": current}:
            return False
    return True
