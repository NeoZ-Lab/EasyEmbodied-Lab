"""Build lightweight, non-executable scene packs for the WebGL viewer.

Each pack is a 4-byte little-endian JSON size, space-padded JSON, then aligned
f32 xyz and u32 triangle arrays. Only MJCF model-local geometry is exported.
"""
import gzip
import hashlib
import json
from pathlib import Path
import struct
import time

import fast_simplification
import mujoco as mj
import numpy as np

from .catalog import create, SCENES
from .common import ASSETS, point

VERSION=3
OUT=ASSETS/"packs"


def paint(m,gi):
    mat=int(m.geom_matid[gi])
    val=m.mat_rgba[mat] if mat>=0 else m.geom_rgba[gi]
    r,g,b,a=(int(round(float(v)*255)) for v in val)
    if m.geom_type[gi]==mj.mjtGeom.mjGEOM_MESH:
        mesh=m.mesh(int(m.geom_dataid[gi])).name or ""
        if max(r,g,b)<73:r,g,b=35,49,62
        elif r==g==b and 115<r<210:r,g,b=235,239,237
        elif min(r,g,b)>243:r,g,b=246,246,240
        if mesh=="logo_link": r,g,b=25,161,147
        if mesh.endswith("head_link"):r,g,b=29,47,58
    return r*65536+g*256+b


def mesh_data(m,mesh,cache):
    v_start=int(m.mesh_vertadr[mesh])
    f_start=int(m.mesh_faceadr[mesh])
    xyz=m.mesh_vert[v_start:v_start+int(m.mesh_vertnum[mesh])].copy()
    tri=m.mesh_face[f_start:f_start+int(m.mesh_facenum[mesh])].copy()
    key=hashlib.sha256(xyz.tobytes()+tri.tobytes()).digest()
    if key in cache:return cache[key]
    # OBJ/DAE seam splits are joined before quadric error simplification.
    unique,reverse=np.unique(xyz.round(7),axis=0,return_inverse=True)
    face=reverse.reshape(-1)[tri]
    target=int(min(14300,3200+np.sqrt(len(face))*21))
    if len(face)>target:
        verts,faces=fast_simplification.simplify(np.asarray(unique,dtype=np.float64),
                           np.asarray(face,dtype=np.int32),target_count=target,agg=6.)
    else:verts,faces=unique,face
    if not len(faces) or not np.isfinite(verts).all() or faces.min()<0 or faces.max()>=len(verts):
        raise ValueError("mesh decimation failed")
    cache[key]=np.asarray(verts,dtype="<f4"),np.asarray(faces,dtype="<u4")
    return cache[key]


def encode(m,scene,cache):
    geom=[]
    meshes={}
    data=bytearray()
    triangles=0
    for i in range(m.ngeom):
        kind=int(m.geom_type[i])
        if m.geom_group[i]==3 or kind in (0,1) or m.geom_rgba[i,3]==0:continue
        name=m.geom(i).name
        if name=="mug":continue
        local=int(m.geom_bodyid[i])
        mesh=int(m.geom_dataid[i]) if kind==7 else -1
        if mesh>=0 and mesh not in meshes:
            xyz,tri=mesh_data(m,mesh,cache)
            meshes[mesh]=[len(data),int(xyz.size),int(tri.size)]
            data.extend(xyz.tobytes())
            data.extend(tri.tobytes())
            triangles+=len(tri)
        geom.append([local,kind,paint(m,i),point(m.geom_size[i],7),
                     point(m.geom_pos[i],7),point(m.geom_quat[i],7),mesh,name])
    info=dict(scene=scene,format=VERSION,bodies=[m.body(i).name for i in range(m.nbody)],
              geoms=geom,meshes=meshes,triangles=triangles)
    raw=json.dumps(info,separators=(',',':')).encode()
    raw+=b' '*((-len(raw))%4)
    return struct.pack("<I",len(raw))+raw+bytes(data),info


def save_extra(m,scene,cache=None):
    out=ASSETS/scene
    out.mkdir(exist_ok=True,parents=True)
    pack,meta=encode(m,scene,cache if cache is not None else {})
    compressed=gzip.compress(pack,compresslevel=5,mtime=0)
    info=dict(sha=hashlib.sha256(pack).hexdigest()[:14],size=len(compressed),
              triangles=meta["triangles"],nb=m.nbody)
    for name,payload in [(scene+".bin.gz",compressed),("index.json",json.dumps(info).encode())]:
        stage=out/(name+".part")
        stage.write_bytes(payload)
        stage.replace(out/name)
    print(scene,info,flush=True)


def bake_cart(cache=None):
    from .cart import garage
    save_extra(garage(),"cart",cache)


def bake_kitchen(cache=None):
    from .kitchen_rig import counter
    save_extra(counter(),"kitchen",cache)


def bake_relay(cache=None):
    from .relay_rig import world
    save_extra(world(),"relay",cache)


def bake_halls(cache=None):
    from .hall import board
    for robot in ("go2","g1"):save_extra(board(robot),"hall-"+robot,cache)


def bake():
    OUT.mkdir(exist_ok=True,parents=True)
    manifest={}
    cache={}
    for key in SCENES:
        t=time.monotonic()
        m=create(key).m
        pack,meta=encode(m,key,cache)
        digest=hashlib.sha256(pack).hexdigest()[:14]
        compressed=gzip.compress(pack,compresslevel=5,mtime=0)
        target=OUT/(key+".bin.gz")
        tmp=target.with_suffix(".part")
        tmp.write_bytes(compressed)
        tmp.replace(target)
        manifest[key]=dict(sha=digest,size=len(compressed),triangles=meta["triangles"],nb=m.nbody)
        print(key,manifest[key],round(time.monotonic()-t,2),flush=True)
    (OUT/"index.json").write_text(json.dumps(manifest,indent=2))
    bake_cart(cache)
    bake_kitchen(cache)
    bake_halls(cache)
    bake_relay(cache)


if __name__=="__main__":bake()
