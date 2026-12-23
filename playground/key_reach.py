"""Five-axis arm control for G1's existing sprung keyboard, including changes of hand position."""
from __future__ import annotations
import math

import mujoco as mj
import numpy as np

from .common import blend,clamp,vec
from .instrument import yt,WHITE_KEYS,LEVEL,PITCH,Pianist,FINGERS,ACTIVE,rig

BASE_C=(WHITE_KEYS.index(48),WHITE_KEYS.index(72))
HOME=(0,False)
WHITE=vec(.369,.0,LEVEL+.0128,0.)
CHROMATIC=vec(.434,.0,LEVEL+.0238,0.)
UP=.019


def midi_name(n):
    if n is None:return "—"
    return ("C","C♯","D","D♯","E","F","F♯","G","G♯","A","A♯","B")[n%12]+str(n//12-1)


def span(side,group=HOME):
    start=BASE_C[side]+group[0]
    high=group[1]
    row=WHITE_KEYS[start:start+5]
    if not high:return row
    return tuple(j+1 if j+1 not in WHITE_KEYS else None for j in row)


def aim(side,group=HOME):
    index,black=group
    mid=BASE_C[side]+2
    y=yt(WHITE_KEYS[mid])-(index+.5*int(black))*PITCH
    target=(CHROMATIC if black else WHITE).copy()
    target[1]=y
    target[3]=(y-yt(WHITE_KEYS[mid]))*2.70
    return target


def transfer(start,end,t):
    a=blend(t)
    dst=(1.-a)*start+a*end
    dst[2]+=UP*math.sin(math.pi*t)**2
    return dst


class KeyReach:
    """Damped 5-D IK for the pad centre and the roll and yaw of the row of pads.

    The free base and sounding key geometry are read from the live simulation.
    FK/IK is evaluated on scratch data, with the finger joints straight. Only the
    torque controller writes to the physical instrument and player.
    """
    def __init__(self,m,d):
        self.m,self.d=m,d
        self.scratch=mj.MjData(m)
        self.arm_ids=m.actuator_trnid[13:23,0].reshape(2,5)
        self.qa=m.jnt_qposadr[self.arm_ids]
        self.va=m.jnt_dofadr[self.arm_ids]
        self.qfinger=m.jnt_qposadr[m.actuator_trnid[23:,0]]
        self.pads=[m.geom("pad"+str(i)).id for i in (2,7)]
        self.palms=[m.body(side+"_wrist_roll_rubber_hand").id for side in ("left","right")]
        self.jac=np.empty((6,m.nv))
        self.current=np.zeros((2,5))
        self.loss=[0.,0.]
        self.goal=[aim(0),aim(1)]
        self.prev=[q.copy() for q in self.goal]

    def step(self,side,wanted,iterations=4):
        m=self.m
        d=self.scratch
        d.qpos[:]=self.d.qpos
        d.qpos[self.qfinger]=0.
        q=self.current[side].copy()
        qa=self.qa[side]
        va=self.va[side]
        g=self.pads[side]
        body=m.geom_bodyid[g]
        base=self.palms[side]
        s,c=math.sin(wanted[3]),math.cos(wanted[3])
        for _ in range(iterations):
            d.qpos[qa]=q
            mj.mj_kinematics(m,d)
            mj.mj_comPos(m,d)
            x=d.xpos[body]+d.xmat[body].reshape(3,3)@m.geom_pos[g]
            y=d.xmat[base].reshape(3,3)[:,1]
            a,b,z=y
            # Target spans [-sin(yaw), cos(yaw), 0] along the keybed.
            error=vec(*(wanted[:3]-x),-.14*z,.14*(-s-a))
            if error@error<1.e-11:break
            mj.mj_jac(m,d,self.jac[:3],self.jac[3:],x,body)
            J=self.jac[:,va]
            # dy = omega x y.
            zrow=.14*(b*J[3]-a*J[4])
            xrow=.14*(z*J[4]-b*J[5])
            J[3]=zrow
            J[4]=xrow
            mat=J[:5]
            dq=np.linalg.solve(mat.T@mat+np.eye(5)*.000013,mat.T@error)
            q+=np.clip(dq,-.076,.076)
            lo,hi=m.jnt_range[self.arm_ids[side]].T
            q=np.clip(q,lo+.004,hi-.004)
        self.loss[side]=float(np.linalg.norm(error[:3]))
        self.current[side]=q
        return q

    def drive(self,player,positions,fingers):
        p=player
        m,d=self.m,self.d
        p.target[23::2]=.242*fingers
        p.target[24::2]=.086*fingers
        for k in range(4):
            a=(k+1)/4
            for side in (0,1):
                new=(1.-a)*self.prev[side]+a*positions[side]
                p.target[13+5*side:18+5*side]=self.step(side,new)
            for _ in range(5):
                d.ctrl[:]=(p.target-d.qpos[p.drive_q])*p.kp-d.qvel[p.drive_v]*p.kd+d.qfrc_bias[p.drive_v]
                mj.mj_step(m,d)
        self.prev=[v.copy() for v in positions]
