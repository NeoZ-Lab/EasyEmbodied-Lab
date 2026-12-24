"""Export an offline, bilingual viewer from the verified test panel."""
from __future__ import annotations

import argparse
from base64 import b64encode
from pathlib import Path
from random import Random
import struct
import zlib

from .design import HERE, SIZE, TICKS, check, digest, encode, file_hash, read
from .probe import _load


def _tile(rgb):
    """Lossless PNG filmstrip. Input frames are the stored native RGB bytes."""
    def chunk(name, data):
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))

    width, height = SIZE * len(TICKS), SIZE
    head = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    scanlines = b"".join(b"\0" + row.tobytes() for row in rgb.transpose(1, 0, 2, 3))
    raw = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + chunk(b"IDAT", zlib.compress(scanlines)) + chunk(b"IEND", b"")
    return b64encode(raw).decode("ascii")


def render(root):
    summary = read(root / "summary.json")
    predictions = read(root / "predictions.json")
    outcomes = read(root / "outcomes.json")
    meta = read(root / "test.json")
    for key, obj in (("outcomes", outcomes), ("predictions", predictions)):
        check(digest(obj) == summary["evidence"][key], "Changed " + key)
    check(digest(meta) == predictions["data"]["metadata"]
          and file_hash(root / "test.npz") == meta["data"], "Changed test frames")
    rgb = _load(root / "test.npz")["rgb"]
    cases = []
    for frames, row, pred in zip(rgb, outcomes["rows"], predictions["rows"], strict=True):
        paths = {k: dict(ok=v["ok"], end=v["end"], seconds=v["seconds"])
                 for k, v in row["outcomes"].items()}
        cases.append(dict(png=_tile(frames), seed=row["seed"], force=row["force_N"],
                          scores=pred["scores"], paths=paths, start=row["start"][:12]))
    # Permutation is independent of outcomes. Do not start with a hand-picked success.
    Random(2319).shuffle(cases)
    data = dict(cases=cases, ticks=TICKS, size=SIZE, views=summary["protocol"]["views"],
                study=read(root / "card.json"), runtime=summary["runtime"])
    template = (HERE / "viewer.html").read_text(encoding="utf-8")
    check(template.count("__DATA__") == 1, "Invalid viewer template")
    return template.replace("__DATA__", encode(data).replace("<", "\\u003c"))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args(argv)
    html = render(args.out)
    path = args.out / "index.html"
    if args.verify:
        check(path.read_text(encoding="utf-8") == html, "Viewer differs from evidence")
    else:
        with path.open("x", encoding="utf-8") as stream:
            stream.write(html)
    print(encode(dict(verified=args.verify, index_sha256=file_hash(path), size=path.stat().st_size)))


if __name__ == "__main__":
    main()
