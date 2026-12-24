"""Paths shared by the independent web and simulator environments."""
import os
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
DATA = Path(os.environ.get("EMBODIED_DATA", CODE / "data")).resolve()
RUN = DATA / "run"
EPISODES = DATA / "episodes"
SOCKET = RUN / "preview.sock"
VIEWERS = RUN / "watching"


def prepare():
    for path in (RUN, EPISODES, DATA / "logs", DATA / "tmp"):
        path.mkdir(parents=True, exist_ok=True, mode=0o700)
    if len(os.fsencode(SOCKET)) >= 108:
        raise ValueError("EMBODIED_DATA path too long for a Unix socket")
