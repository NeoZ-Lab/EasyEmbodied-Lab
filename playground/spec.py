"""Dependency-free parameters shared by data collection, training, and inference."""
from paths import DATA

FAMILIES=("arm","home","go2","g1","piano")
HORIZON={"arm":3,"home":3,"go2":2,"g1":2,"piano":1}
CONTEXT=3
FEATURE_VERSION=2
STREAMS=DATA/f"playground/training/state-v{FEATURE_VERSION}"
OUT=DATA/f"playground/policies/state-v{FEATURE_VERSION}"
