"""Resume public weight downloads in verified byte ranges. No Hugging Face login required."""
import argparse
import concurrent.futures
import fcntl
import hashlib
import json
from pathlib import Path
import random
import shutil
import threading
import time

import requests

from paths import DATA

MODELS = json.loads(Path(__file__).with_name("weights.json").read_text())
LOCAL = threading.local()
CDN = {}
LOCK = threading.Lock()


def range_url(url):
    # Reuse the public, time-limited redirect for a single artifact across its byte ranges.
    with LOCK:
        if url not in CDN or CDN[url][1] < time.monotonic():
            with requests.get(url, stream=True, allow_redirects=False, timeout=(15,30)) as r:
                r.raise_for_status()
                if not r.is_redirect:
                    return url
                address = r.headers["Location"]
                if not address.startswith("https://"):
                    raise IOError("Expected HTTPS artifact URL")
                CDN[url] = (address, time.monotonic() + 2300)
        return CDN[url][0]


def digest(path, size, expected):
    if path.stat().st_size != size:
        return False
    h = hashlib.sha256() if len(expected) == 64 else hashlib.sha1(b"blob %d\0" % size)
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024**2), b""):
            h.update(chunk)
    return h.hexdigest() == expected


def fetch_piece(url, dst, first, stop, size):
    if not hasattr(LOCAL, 'session'):
        LOCAL.session = requests.Session()
    for attempt in range(36):
        have = dst.stat().st_size if dst.exists() else 0
        start = first + have
        if start == stop:
            return
        if start > stop:
            raise ValueError(f"Unexpected length: {dst}")
        headers = {"Accept-Encoding": "identity"}
        if first or start or stop < size:
            headers["Range"] = f"bytes={start}-{stop-1}"
        try:
            session = LOCAL.session
            endpoint = url
            if not url.startswith("https://dl.fbaipublicfiles.com/") and size > 5000000 and attempt % 5 != 4:
                endpoint = range_url(url)
            with session.get(endpoint, headers=headers, timeout=(13, 30), stream=True) as resp:
                if resp.status_code in (401, 403):
                    with LOCK:
                        CDN.pop(url, None)
                resp.raise_for_status()
                if resp.status_code == 206:
                    if resp.headers.get('Content-Range') != f"bytes {start}-{stop-1}/{size}":
                        raise IOError("Unexpected Content-Range")
                elif start or stop < size or resp.status_code != 200:
                    raise IOError("Server ignored Range")
                with dst.open("ab") as out:
                    since = time.monotonic()
                    for buf in resp.iter_content(128 * 1024):
                        out.write(buf)
                        elapsed = time.monotonic() - since
                        if elapsed > 35 and (out.tell()-have)/elapsed < 65536 and attempt < 12:
                            raise IOError("Slow stream, resuming at last byte")
            if dst.stat().st_size == stop - first:
                return
        except (OSError, requests.RequestException) as e:
            if attempt % 4 == 3:
                print("retry", dst.parent.name, dst.name, attempt, type(e).__name__, flush=True)
            time.sleep(min(10, attempt+1) * (0.5+random.random()))
    raise IOError(f"Repeated transfer failures at {dst}")


def get_model(name, workers, block, override=None):
    info = MODELS[name]
    base = override or f"https://huggingface.co/{info['repo']}/resolve/{info['revision']}/"
    root = DATA / "models" / name
    root.mkdir(parents=True, exist_ok=True)
    temp = DATA / "cache/parts" / name
    temp.mkdir(parents=True, exist_ok=True)
    with (temp / ".lock").open("a") as lock, concurrent.futures.ThreadPoolExecutor(workers) as threads:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        groups = {}
        for rel, (size, checksum) in sorted(info['files'].items(), key=lambda item: item[1][0]):
            dest = root / rel
            if dest.is_file():
                if not digest(dest, size, checksum):
                    raise ValueError(f"Unverified pre-existing file {dest}")
                print("OK", name, rel, flush=True)
                continue
            dest.parent.mkdir(exist_ok=True, parents=True)
            parts = temp / checksum
            parts.mkdir(exist_ok=True)
            work = [(base + info['prefix'] + rel, parts / f"{first:012}", first, min(first+block,size), size)
                    for first in range(0, size, block)]
            groups[rel] = (work, [threads.submit(fetch_piece, *a) for a in work])
        for rel, (work, jobs) in groups.items():
            for job in jobs:
                job.result()
            dest = root / rel
            size, checksum = info["files"][rel]
            stage = dest.with_name(dest.name + ".part")
            with stage.open('wb') as stream:
                for _, part, *_ in work:
                    with part.open('rb') as src:
                        shutil.copyfileobj(src, stream, 4*1024**2)
            if not digest(stage, size, checksum):
                raise ValueError(f"Bad digest {stage}; check {temp/checksum}")
            stage.replace(dest)
            for _, part, *_ in work:
                part.unlink()
            print("Verified", name, rel, size, flush=True)
        (root / ".verified").write_text(json.dumps(dict(repo=info["repo"], revision=info['revision'])))
        print("Ready", name, flush=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('names', nargs='+', choices=MODELS)
    p.add_argument('--workers', type=int, default=6)
    p.add_argument('--block-mib', type=int, default=12)
    args = p.parse_args()
    for model in args.names:
        get_model(model, args.workers, args.block_mib*1024**2)
