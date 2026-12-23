"""Deployment observations and setpoints, kept separate from episode scores and fault schedules."""
from __future__ import annotations
import numpy as np
from .common import vec, TAU
from .optic import calibration, capture

from .spec import FAMILIES, HORIZON, CONTEXT, FEATURE_VERSION


def landmarks(w):
    """Coordinates averaged over visible pixels on a fixed, calibrated segmentation/depth camera."""
    p=vec(.486,0.,.851)
    rays=calibration(.34,.58,49)
    ids,hit=capture(w.m,w.d,p,rays)
    groups=("door_tab","mug","tray_top") if w.house else ("door_tab","drawer_tab","switch_cap")
    result=[]
    for name in groups:
        pts=hit[ids==w.m.geom(name).id]
        if len(pts):
            result.extend(np.mean(pts,axis=0))
            result.append(len(pts))
        else:result.extend([0.]*4)
    return result


def observation(w):
    v=w.d.qvel
    pos=w.d.qpos
    if w.scene in ("arm","home"):
        x=[*w.robot.tip,w.robot.width,*(v[7:9]),*landmarks(w)]
    elif w.scene in ("g1","go2"):
        rot=w.d.xmat[1].reshape(3,3)
        x=[*(rot.T@v[:3]),*v[3:6],*rot[2,:2],pos[2],
           *(pos[7:19]-w.walker.home),*v[6:18]]
    else:
        ids=w.player.keys[w.finger_ids]
        x=[*pos[ids],*v[w.key_dof],
           *pos[w.player.drive_q[23::2]]]
    return np.asarray(x,dtype=np.float32)


def command(w):
    if w.scene in ("arm","home"):
        u=[*w.robot.desired,w.robot.open]
    elif w.scene in ("go2","g1"):
        a=TAU*w.d.time/(.8 if w.human else .6)
        u=[*w.current_cmd,*w.walker.command,np.sin(a),np.cos(a)]
    else:
        u=w.intended
    return np.asarray(u,dtype=np.float32)
