"""Run one trained Panda value model through the ordinary --policy hook. Author ZZH."""
import os

from easyembodied.intervention import load_model, predict

PORTS = ("cup.check",)
HZ = None

path = os.environ.get("EASYEMBODIED_INTERVENTION")
if not path:
    raise ValueError("Set EASYEMBODIED_INTERVENTION to a trained intervention JSON checkpoint")
MODEL = load_model(path)
MODEL_SHA256 = MODEL["sha256"]
REQUIRES = {
    "depth": ("displacement_mm",),
    "jepa": ("ratio",),
    "pair": ("displacement_mm", "ratio"),
    "surface": ("displacement_mm", "history", "estimated_mm"),
    "joint": ("displacement_mm", "history", "estimated_mm", "ratio"),
}[MODEL["view"]]


def choose(obs):
    return predict(MODEL, obs)["action"]
