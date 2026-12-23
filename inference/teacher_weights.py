"""Extract only the teacher from the official V-JEPA 2.1 checkpoint ZIP via HTTP ranges."""
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
import fcntl
import hashlib
import io
import os
import pickle
import shutil
import zipfile

import numpy as np
from safetensors.numpy import save_file

from inference.fetch import fetch_piece
from paths import DATA

URL = "https://dl.fbaipublicfiles.com/vjepa2/vjepa2_1_vitg_384.pt"
LENGTH = 16878318788
HEAD = "d44198585fd422574f4d9908a0b1c46e4bfd78cb184290fc1ca1b4644c32ba56"
TAIL = "5f99ffa243ecea87b6afb266972ba20299864000fd6b20f5810c455ffd163b99"
# Offsets are pinned by the ZIP directory at the end of the public release.
START, END = 7472441624, 11985129368
CHUNK = 12 * 1024**2
MODEL = DATA / "models/vjepa2_1_vitg_384.safetensors"
SAFE_SHA256 = "7c38cab7a53cba84fbeb43040575f7018a5ef73e2685eaa74e3f8f12637d1580"


def verify_teacher(path):
    with path.open("rb") as file:
        if hashlib.file_digest(file, "sha256").hexdigest() != SAFE_SHA256:
            raise ValueError(f"V-JEPA teacher SHA-256 mismatch at {path}")


class Metadata(pickle.Unpickler):
    """Parse tensor descriptions only. Do not import or instantiate checkpoint classes."""
    def find_class(self, module, name):
        return {("torch", "FloatStorage"): "float32",
                ("torch._utils", "_rebuild_tensor_v2"): lambda *args: args[:4],
                ("collections", "OrderedDict"): OrderedDict}[(module, name)]

    def persistent_load(self, value):
        return value


def extract(checkpoint):
    tensors = {}
    with zipfile.ZipFile(checkpoint) as z:
        descriptions = Metadata(io.BytesIO(z.read("latest.pth/data.pkl"))).load()["target_encoder"]
        if len(descriptions) != 494:
            raise ValueError("Unexpected target encoder")
        for name, (storage, offset, shape, strides) in descriptions.items():
            _, kind, key, _, size = storage
            item = z.getinfo("latest.pth/data/" + key)
            if not (START <= item.header_offset < END and item.file_size == size*4 and offset == 0):
                raise ValueError(f"Unexpected storage for {name}")
            # ZipFile.read validates the CRC of each individual tensor.
            value = np.frombuffer(z.read(item), dtype=kind).reshape(shape)
            if tuple(n // value.itemsize for n in value.strides) != strides:
                raise ValueError(f"Non-contiguous tensor {name}")
            tensors[name.removeprefix("module.backbone.")] = value
    tmp = MODEL.with_suffix(".partial")
    save_file(tensors, tmp)
    verify_teacher(tmp)
    tmp.replace(MODEL)


def prepare_teacher():
    if MODEL.exists():
        verify_teacher(MODEL)
        print("Already extracted", MODEL)
        return
    work = DATA / "cache/parts/teacher"
    work.mkdir(exist_ok=True, parents=True)
    head, tail = work/"head", work/"tail"
    fetch_piece(URL, head, 0, 500000, LENGTH)
    fetch_piece(URL, tail, LENGTH-1200000, LENGTH, LENGTH)
    for piece, expected in [(head, HEAD), (tail, TAIL)]:
        if hashlib.sha256(piece.read_bytes()).hexdigest() != expected:
            raise ValueError("Official checkpoint differs from pinned metadata")
    partial = work/"source.sparse"
    pieces = []
    with ThreadPoolExecutor(int(os.getenv("TEACHER_WORKERS", "6"))) as pool, partial.open("wb") as out:
        out.write(head.read_bytes())
        out.seek(LENGTH-tail.stat().st_size)
        out.write(tail.read_bytes())
        jobs = []
        for pos in range(START, END, CHUNK):
            piece = work/str(pos)
            pieces.append(piece)
            jobs.append(pool.submit(fetch_piece, URL, piece, pos, min(END,pos+CHUNK), LENGTH))
        out.seek(START)
        for i, job in enumerate(jobs):
            job.result()
            with pieces[i].open("rb") as stream:
                shutil.copyfileobj(stream, out)
            if i % 20 == 0:
                print(f"Teacher {i+1}/{len(jobs)}", flush=True)
    MODEL.parent.mkdir(exist_ok=True, parents=True)
    extract(partial)
    for file in [partial, *pieces]:
        file.unlink()
    print("Prepared", MODEL)


def main():
    cache = DATA / "cache"
    cache.mkdir(exist_ok=True, parents=True)
    with (cache / "teacher.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        prepare_teacher()


if __name__ == "__main__":
    main()
