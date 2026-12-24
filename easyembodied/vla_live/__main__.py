"""One offline CPU A/B prediction from an existing data volume. Author ZZH."""
import argparse
import json
import os
from pathlib import Path

from .data import MASKS
from .session import Session


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frame", type=int, default=1, choices=range(24))
    parser.add_argument("--mask", choices=MASKS, default="none")
    parser.add_argument("--instruction", help="Omit for original. Supply an empty string to clear the prompt.")
    args = parser.parse_args()
    if not os.environ.get("EMBODIED_DATA"):
        parser.error("Set EMBODIED_DATA to the prepared data volume")
    root = Path(os.environ["EMBODIED_DATA"]) / "lab-platform/phase4/vla-inputs"
    session = Session(root)
    try:
        params = {k: v for k, v in vars(args).items() if v is not None}
        print(json.dumps(session.run(params), allow_nan=False, ensure_ascii=False, indent=2))
    except (ValueError, RuntimeError) as error:
        parser.error(str(error))
    finally:
        session.close()


if __name__ == "__main__":
    main()
