"""Report dependency versions without importing the physics engine."""
from importlib import metadata
from pathlib import Path
import platform
import sys


def pins():
    requirements = Path(__file__).with_name("requirements.txt").read_text(encoding="utf-8")
    return dict(line.split("==") for line in requirements.splitlines() if "==" in line)


def versions():
    info = {"python": platform.python_version()}
    for name in pins():
        try:
            info[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            info[name] = "missing"
    return info


def difference(found):
    mismatches = [f"{name} {found[name]} (expected {expected})"
                  for name, expected in pins().items() if found[name] != expected]
    if not found["python"].startswith("3.12."):
        mismatches.insert(0, "Python " + found["python"] + " (tested on 3.12)")
    if not mismatches:
        return ""
    return ("Panda reference environment differs: " + ", ".join(mismatches)
            + ". Physics and vote matches may change. Keep Panda separate from LIBERO."
            + " See panda_lab/README.md.")


def warn():
    found = versions()
    message = difference(found)
    if message:
        print(message, file=sys.stderr)
    return found
