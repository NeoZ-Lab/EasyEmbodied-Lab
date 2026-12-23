"""Make an allow-listed private CPU asset bundle for use alongside the code in home.

Does not copy the working tree, venv, private model weights, logs, system config
or credentials. The target directory is outside the folders served by the app.
"""
from __future__ import annotations
import gzip
import hashlib
import io
import json
import os
import tarfile
from pathlib import Path
from paths import DATA

ROOT=DATA/"playground"
OUTPUT=ROOT/"export"
PREFIX="playground/"
FILES=(
    "assets","demos/fork","policies","showcase","offline/Embodied-replay.html",
    "offline/replay.sha256","offline/Embodied-challenge.html","offline/challenge.sha256","vendor/three",
    "export/Embodied-analysis.html","export/Embodied-analysis.html.sha256",
    "export/Embodied-evidence.zip","export/Embodied-evidence.zip.sha256",
    "deps/menagerie/panda","deps/go2_atomic/LICENSE",
    "deps/go2_atomic/go2_atomic_skills/assets/go2_mjcf",
    "deps/unitree_rl_gym/LICENSE",
    "deps/unitree_rl_gym/resources/robots/g1_description/g1_23dof.xml",
    "deps/unitree_rl_gym/resources/robots/g1_description/meshes",
    "qa/cup-choice/evidence.json","qa/cup-choice/raw.json",
)
ALLOWED={".xml",".json",".npz",".js",".obj",".stl",".bin.gz",".mp4",".webp",".png",".html",".md",".lst",".sha256",".zip"}
CHECK=("sk-"+"[a-zA-Z0-9_-]{19,}",r"Authorization:\s*Bearer\s+",r"-----BEGIN "+"[A-Z ]*PRIVATE KEY-----")


def entries():
    seen=set()
    for rel in FILES:
        first=ROOT/rel
        if not first.exists():raise FileNotFoundError(rel)
        group=[first] if first.is_file() else sorted(first.rglob("*"))
        for path in group:
            if path.is_dir():continue
            if path.is_symlink() or not path.resolve().is_relative_to(ROOT.resolve()):raise RuntimeError(path)
            if path.name!="LICENSE" and path.suffix.lower() not in ALLOWED and not path.name.endswith(".bin.gz"):
                raise ValueError(path)
            arc=PREFIX+str(path.relative_to(ROOT))
            if arc in seen:raise ValueError(arc)
            seen.add(arc)
            yield arc,path


def include(tf,name,data):
    info=tarfile.TarInfo(name)
    info.mode=0o600
    info.size=len(data)
    info.mtime=0
    tf.addfile(info,io.BytesIO(data))


def pack():
    import re
    OUTPUT.mkdir(exist_ok=True,mode=0o700)
    final=OUTPUT/"studio-cpu-assets.tar.gz"
    temp=OUTPUT/f".partial-{os.getpid()}"
    hashes={}
    try:
        with temp.open("wb") as sink,gzip.GzipFile(filename="",mode="wb",fileobj=sink,compresslevel=3,mtime=0) as z:
            with tarfile.open(mode="w|",fileobj=z) as tf:
                for arc,path in entries():
                    buf=path.read_bytes()
                    if path.suffix in (".json",".js",".md",".xml"):
                        txt=buf.decode("utf8")
                        if any(re.search(p,txt) for p in CHECK) or "/home/" in txt or "/data-store/" in txt:
                            raise RuntimeError("potential private content in "+arc)
                    hashes[arc]=hashlib.sha256(buf).hexdigest()
                    include(tf,arc,buf)
                include(tf,PREFIX+"FILES.sha256","".join(f"{h}  {key}\n" for key,h in hashes.items()).encode())
        with tarfile.open(temp,"r|gz") as tf:
            found=set()
            for info in tf:
                if info.name==PREFIX+"FILES.sha256":continue
                member=tf.extractfile(info)
                if member is None or hashlib.file_digest(member,"sha256").hexdigest()!=hashes[info.name]:
                    raise RuntimeError("asset verification failed")
                found.add(info.name)
            if set(hashes)!=found:raise RuntimeError("missing files")
        temp.replace(final)
        with final.open("rb") as f:sha=hashlib.file_digest(f,"sha256").hexdigest()
        (OUTPUT/"studio-cpu-assets.tar.gz.sha256").write_text(sha+"  "+final.name+"\n")
        print(final,len(found),"files",final.stat().st_size,"bytes",sha)
    finally:temp.unlink(missing_ok=True)


if __name__=="__main__":pack()
