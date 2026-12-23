"""Pinned LIBERO-Pro Spatial position swaps, separate from the standard assets.

Download only the ten task definitions and corresponding initial state arrays.
Keep the benchmark's model prompts, physics and success predicates unchanged.
"""
from hashlib import sha256
import os
from pathlib import Path
import pickle
import runpy
import subprocess
import tempfile
from zipfile import ZipFile

import numpy as np

from paths import DATA


REV = "c86fc3b8293185a6f373677018ff3e37f8391602"
URL = f"https://huggingface.co/datasets/zhouxueyang/LIBERO-Pro/resolve/{REV}/"
SOURCE = DATA/"deps/LIBERO/libero/libero"
ROOT = DATA/"datasets/libero-pro"/REV
# Ordered by the pinned LIBERO task map. BDDL, archive and little-endian f64 bytes.
DIGESTS = [
    [
        "d48b60ebde545e9de0bae54a72633532833d9c5feea88687c0e020c27ee70269",
        "b03c5dcddce5c6e2cf687861caed0b677faab935ee5a1513a69eb4bb6caf5589",
        "3dab04615fd912cd3b48c6a0b990f8301e2504f73cb095fc54c18a768c91aa97"
    ],
    [
        "d2d1f28ac727dc4223e23432ffc56847044efd178b7042c9d74b9208002f05f9",
        "512884d238b024131946aea6a8e84c5410a2ede02d208133b1126c9ce90be8bc",
        "9d84a7f4e8ca8ff3bcefbdec33eb88a385697b6e76e1f2e2b25560ae1227146e"
    ],
    [
        "0a0cfe5645eb759f3878b589bb3e28492a224003a00d8515cfb760dbf113a256",
        "c432f4d3456b0ac50fd7f3ad71d7f997a702507f1918dbfb9e8444d9e00e8c40",
        "a85bb0da815a99b174030fd30ae04037a6e625c621213dd63e99cee02b9d6dbb"
    ],
    [
        "bbe576acd7d1caa5fc49c940b9078ce7eec6aa7f0e4423d4f862a7276f47edad",
        "d0a4720d847e85060f5bf0a3609d3a8dd9916242b60398f857922be24607e95e",
        "1c84cabd1720fe1374421ac123988cb146f237ec370b0d459399114428f1dee1"
    ],
    [
        "f4be36409e162da8073f3f84fc1eff1cfb94150e7642ef4f8467bcf2fb0addf4",
        "26e1d094660fc552e5e7496ac9bca46ba4427b48f4953db2fe277ba084158148",
        "bb7983ee718ccc128392475c74b218d8181e09d5fd5dd0ec866d58eaad3811f6"
    ],
    [
        "d8947a72b5c586a7dcf31605f3cab3b915726acf91e8f1e98d470468264a138e",
        "06bcf32eb88b0f3b51faf19d5cd4f0a8149024699f695f81673cb99113b32977",
        "f8b0b4f26d6ccef011b6b3fc0d2aec96fac523c70fe43e6fc3db57ec6e5f1e99"
    ],
    [
        "5bae2baa43f21b1f4e7ddf4053b902aad6792e339d51bf2e2375d78e007a6d7f",
        "bbc72f97e5f35e9793cace6cef334b693e6f0eb7a23d23b0fed39a4db4792bc4",
        "1491b4bc50e6b9d1368ceeead344fa41d9314dc503e0d47e5f86152ef6b8b9f4"
    ],
    [
        "e2dcdf7743d999cd9f38581a65fca2e066fc9736ec60075f95337c3ca3ca7286",
        "c2c9e517af8e25b1c0bd21152c7603986380e4b8392a43032f76b2ed4c5d4374",
        "1f59ea610598558ac7139cef51f9ef30a9ddc86bd59f4ea6c7c2edff038eabe0"
    ],
    [
        "4c5f0591a1a381be994c7f60a24e73358198310bda48221c3322d032c2278453",
        "ba9041b336af39ccc651c40c10bc89391f9b3330c5399a0822ac47f49b16ac66",
        "994abd38f5daa1f2519e645ff7355e15753e898a2b17627e6195170d1f04c4f4"
    ],
    [
        "58a27038f68d677d68f71b5a9033abc7a70a2ae9a3e204a4a1ee32efbcc2179d",
        "6d49d2e7e0c5f43a46445d458283e535bf49fbd92ee8519de5cee9ef44c3c0de",
        "58c04f35653aca8b68d5fcb5d3b1de2144803073c6a6df4e1cb18ba8f0d99d60"
    ]
]


def task_name(task, layout="standard"):
    if layout not in ("standard","swap") or task not in range(10):
        raise ValueError("Expected a valid Spatial task and layout")
    return ("libero_spatial_swap_t" if layout=="swap" else "libero_spatial_t")+str(task)


def provenance(task):
    bddl, archive, states = DIGESTS[task]
    return dict(layout="swap",dataset="zhouxueyang/LIBERO-Pro",revision=REV,
                bddl_sha256=bddl,archive_sha256=archive,states_sha256=states)


def recorded_layout(meta):
    """Reject a missing or contradictory data revision on a swapped episode."""
    if not meta["task"].startswith("libero_spatial_swap_t") and "layout_info" not in meta:
        return "standard"
    task = int(meta["task"].rsplit("t",1)[1])
    if meta["task"]!=task_name(task,"swap") or meta.get("layout_info")!=provenance(task):
        raise ValueError("Missing or mismatched LIBERO-Pro revision or input hashes")
    return "swap"


def stems():
    return runpy.run_path(str(SOURCE/"benchmark/libero_suite_task_map.py"))["libero_task_map"]["libero_spatial"]


def files(task):
    stem=stems()[task]
    return (ROOT/"bddl_files/libero_spatial_swap"/(stem+".bddl"),
            ROOT/"init_files/libero_spatial_swap"/(stem+".pruned_init"),
            ROOT/(task_name(task,"swap")+".npy"))


def checked(arr,task):
    if (not isinstance(arr,np.ndarray) or arr.shape!=(50,92) or arr.dtype!=np.dtype("<f8")
            or not np.isfinite(arr).all() or sha256(arr.tobytes()).hexdigest()!=DIGESTS[task][2]):
        raise ValueError(f"Invalid LIBERO-Pro state array for task {task}")
    return arr


def inputs(task):
    """Check bytes before constructing an environment, including in replay."""
    bddl,_,npy=files(task)
    if not bddl.is_file() or not npy.is_file():
        raise ValueError("Missing LIBERO-Pro input. Run ./lab setup-swap")
    if sha256(bddl.read_bytes()).hexdigest()!=DIGESTS[task][0]:
        raise ValueError(f"Unexpected LIBERO-Pro task file {bddl}")
    return bddl,checked(np.load(npy,allow_pickle=False),task)


def ensure_file(path,expected):
    if path.exists():
        if sha256(path.read_bytes()).hexdigest()!=expected:
            raise ValueError(f"Existing file does not match pinned input: {path}")
        return
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as temp:
        part=Path(temp.name)
    try:
        subprocess.run(["curl","-fsSL","--proto","=https","--max-time","90","--retry","3",
                        "-o",str(part),URL+path.relative_to(ROOT).as_posix()],check=True)
        if sha256(part.read_bytes()).hexdigest()!=expected:
            raise ValueError(f"Unexpected download {path}")
        os.replace(part,path)
    finally:
        part.unlink(missing_ok=True)


class ArrayReader(pickle.Unpickler):
    allowed = {("numpy.core.multiarray","_reconstruct"):np.core.multiarray._reconstruct,
               ("numpy","dtype"):np.dtype,("numpy","ndarray"):np.ndarray}

    def find_class(self,module,name):
        return self.allowed[(module,name)]


def prepare():
    for task in range(10):
        bddl,archive,npy=files(task)
        for p,digest in zip((bddl,archive),DIGESTS[task][:2]):
            ensure_file(p,digest)
        original=(SOURCE/"bddl_files/libero_spatial"/bddl.name).read_text()
        swap=bddl.read_text()
        # Only change the initial placement rules. No task, object or goal edit.
        if (original==swap or original.partition("(:init")[0]!=swap.partition("(:init")[0]
                or "(:goal" not in swap or original.partition("(:goal")[2]!=swap.partition("(:goal")[2]):
            raise ValueError(f"Unexpected BDDL change for task {task}")
        with ZipFile(archive) as z, z.open("archive/data.pkl") as f:
            arr=checked(ArrayReader(f).load(),task)
        if not npy.exists():
            with tempfile.NamedTemporaryFile(dir=ROOT,delete=False) as out:
                part=Path(out.name)
                np.save(out,arr,allow_pickle=False)
            os.replace(part,npy)
        inputs(task)
        print(task_name(task,"swap"),len(arr),"states",DIGESTS[task][2][:12],flush=True)


if __name__=="__main__":
    prepare()
