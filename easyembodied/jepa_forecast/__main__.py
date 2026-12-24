"""Measure displacement forecasts after freezing all test predictions."""
import argparse
from pathlib import Path

from ..jepa_study.design import encode
from . import model, sensors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("fit", "observe", "predict", "measure", "report", "verify"))
    parser.add_argument("--reference", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--checkpoint", type=Path)
    a = parser.parse_args()
    args = (a.reference, a.out)
    if a.mode == "fit":
        result = model.fit(*args)
    elif a.mode == "observe":
        result = sensors.observe(*args, a.workers)
    elif a.mode == "predict":
        if not a.source or not a.checkpoint:
            parser.error("Supply local --source and --checkpoint paths")
        result = sensors.predict(*args, a.checkpoint, a.source)
    elif a.mode == "measure":
        result = sensors.measure(*args, a.workers)
    else:
        from .report import report
        result = report(*args, verify=a.mode == "verify")
    print(encode(result))


if __name__ == "__main__":
    main()
