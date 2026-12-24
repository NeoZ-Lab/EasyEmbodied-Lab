"""Export an interactive, silent point-forecast lesson from a verified V-JEPA experiment."""
from __future__ import annotations

import argparse
from base64 import b64encode
from pathlib import Path
from random import Random
import struct
import zlib

from ..config import require
from ..jepa_study.design import EARLY, SIZE, encode, read, file_hash


def film(rgb):
    """Store four unaltered RGB frames in acquisition order in a single lossless strip."""
    def chunk(name, raw):
        return struct.pack(">I", len(raw)) + name + raw + struct.pack(">I", zlib.crc32(name + raw))

    require(rgb.shape == (len(EARLY), SIZE, SIZE, 3) and rgb.dtype.name == "uint8", "Invalid camera frames")
    data = b"".join(b"\0" + line.tobytes() for line in rgb.transpose(1, 0, 2, 3))
    ihdr = struct.pack(">IIBBBBB", len(EARLY)*SIZE, SIZE, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(data, 7)) + chunk(b"IEND", b"")
    return b64encode(png).decode("ascii")


def render(reference, study):
    import numpy as np
    from ..jepa_forecast.model import _load
    from ..jepa_forecast.report import report

    report(reference, study, verify=True)
    panel = read(study / "summary.json")
    meta = read(study / "test.json")["rows"]
    inputs = _load(study / "test.npz")
    predictions = _load(study / "predictions.npz")
    future = _load(study / "future.npz")["surface"].astype(np.float64)
    target = (future - inputs["surface"][:, -1].astype(np.float64)) * 1000
    stats = panel["all"]["methods"]
    require(set(predictions) == set(stats), "Incomplete set of methods")
    for key, values in predictions.items():
        error = np.linalg.norm(target - values, axis=1)
        require(abs(float(error.mean()) - stats[key]["mean_mm"]) < 1e-8, "Incorrect score")
    cases = []
    for i, row in enumerate(meta):
        cases.append(dict(seed=row["seed"], force=row["force_N"], clip=row["early_clip"],
                          film=film(inputs["rgb"][i]), target=target[i].tolist(),
                          vectors={name: values[i].tolist() for name, values in predictions.items()}))
    Random(11973).shuffle(cases)
    document = encode(dict(cases=cases, size=SIZE, ticks=EARLY, scores=stats,
                           evidence=panel["evidence"], primary=panel["primary"]))
    template = Path(__file__).with_name("forecast.html").read_text(encoding="utf-8")
    require(template.count("__DATA__") == 1, "Expected one evidence slot")
    return template.replace("__DATA__", document.replace("<", r"\u003c"))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reference", type=Path, required=True, help="Original V-JEPA study")
    p.add_argument("--study", type=Path, required=True, help="Displacement forecast study")
    p.add_argument("--verify", action="store_true", help="Verify an existing page")
    args = p.parse_args(argv)
    body = render(args.reference, args.study)
    path = args.study / "index.html"
    if args.verify:
        require(body == path.read_text(encoding="utf-8"), "Forecast lesson differs from verified evidence")
    else:
        with path.open("x", encoding="utf-8") as f:
            f.write(body)
    print(path.name, path.stat().st_size, file_hash(path))


if __name__ == "__main__":
    main()
