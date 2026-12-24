"""Extract the target encoder from a trusted local V-JEPA 2.1 ViT-g/384 checkpoint."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from .design import MODEL_SHA, check, file_hash


def convert(source, out):
    import torch
    from safetensors.numpy import save_file

    check(not out.exists(), "Choose a new output file")
    checkpoint = torch.load(source, map_location="cpu", mmap=True, weights_only=True)
    tensors = {k.removeprefix("module.").removeprefix("backbone."): v.detach().contiguous().numpy()
               for k, v in checkpoint["target_encoder"].items()}
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        path = Path(tmp) / "target.safetensors"
        save_file(tensors, path)
        check(file_hash(path) == MODEL_SHA, "Unexpected target encoder hash")
        os.link(path, out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    convert(args.checkpoint, args.out)
    print(MODEL_SHA)


if __name__ == "__main__":
    main()
