"""Small RGB/depth views from MuJoCo ray intersections.

Cameras are calibrated in the simulator. The arm itself is masked; the returned
segmentation uses synthetic IDs. No learned object recognition is implied.
"""
from __future__ import annotations
from functools import lru_cache
import base64
import math
import numpy as np
import mujoco as mj

from .common import point, vec
from .workbench import DRAW, SWITCH, MUG_H, slider

GROUPS=np.array([1,0,0,0,1,0],np.uint8)
TAGS={"drawer":"drawer_tab","door":"door_tab","switch":"switch_cap","cup":"mug"}
LABEL={"drawer":"抽屉拉手","door":"柜门把手","switch":"按钮","cup":"杯口"}
SIZE=47


@lru_cache(maxsize=32)
def calibration(width,height,N=SIZE):
    a,b=np.mgrid[-1.:1.:complex(0,N),-1.:1.:complex(0,N)]
    ray=np.stack((b*width,-a*height,-np.ones_like(a)),axis=2).reshape(-1,3)
    return np.ascontiguousarray(ray / np.linalg.norm(ray,axis=1,keepdims=True))


def capture(m,d,eye,rays):
    n=len(rays)
    ids=np.empty(n,np.int32)
    distances=np.empty(n,np.float64)
    mj.mj_multiRay(m,d,eye,rays.ravel(),GROUPS,1,-1,ids,distances,n,1.5)
    xyz=eye[None,:]+distances[:,None]*rays
    return ids,xyz


def observe(world,name,*,show=False):
    m=world.m
    if name=="cup":
        eye=world.robot.tip.copy()
        rays=calibration(.446,.446)
    elif name=="door":
        x,y,z=slider(world.house)
        eye=vec(x,y+.093,.61)
        rays=calibration(.326,.37)
    elif name=="drawer":
        eye=DRAW+[-.069,0,.47]
        rays=calibration(.34,.37)
    else:
        eye=SWITCH+[0,0,.41]
        rays=calibration(.30,.29)
    ids,all_hits=capture(m,world.d,eye,rays)
    target=m.geom(TAGS[name]).id
    mask=ids==target
    if name=="switch":mask=m.geom_bodyid[ids]==m.body("button_body").id
    hit=all_hits[mask]
    if len(hit)<4:return None
    h=np.percentile(hit[:,2],96)
    # Only use points on the top face, not the side silhouette.
    plane=hit[hit[:,2]>h-.0012]
    if len(plane)<3:return None
    low=np.min(plane,axis=0)
    high=np.max(plane,axis=0)
    pt=(low+high)*.5
    pt[2]=h
    if name=="cup":
        if min(high[0]-low[0],high[1]-low[1])<.035:return None
        # Exclude handle, rim and vessel walls using the named contact hull.
        pt[:2]=plane.mean(axis=0)[:2]
        pt[2]-=MUG_H*.5
    if show:
        # Tiny indexed raster for the browser. Quantize RGB into 3/3/2 bits.
        col=np.clip(m.geom_rgba[ids,:3]*255,0,255).astype(np.uint8)
        col[ids<0]=[235,240,232]
        col[mask]=[22,192,151] if name in ("drawer","cup") else [234,106,47]
        rgb=(col[:,0]&224) | ((col[:,1]>>3)&28) | (col[:,2]>>6)
        world.optic=dict(rgb=base64.b64encode(rgb.tobytes()).decode("ascii"),
                         size=SIZE,kind=name,label=LABEL[name],tick=world.frame,
                         at=point(pt,4),pixels=int(len(plane)),origin=point(eye))
    return pt


def displacement(name,pt,house):
    if name=="drawer":return float(DRAW[0]-pt[0])
    if name=="door":return float(pt[1]-slider(house)[1])
    return float(SWITCH[2]+.0015-pt[2])
