"""Stop immediately after the first squeeze and choose one of three physical continuations."""
from __future__ import annotations
import base64
import copy
from functools import lru_cache
from io import BytesIO
import numpy as np
import mujoco as mj
from PIL import Image

from .finger_policy import LABELS,CHOICES,VERSION,fingerprint,votes,decide
from .finger_watch import FingerWatch
from .kitchen import Kitchen,STATION,STOCK,vec,carry_sequence,counter
from .plans import frozen

TASK="kitchen-watch"
OPTIONS=("flash","coach","gap","geometry","jepa","lift","hold","align")
KINDS=("jam","short","normal","combined","recovered")
LABEL={"normal":"正常","recovered":"短时阻塞后已恢复","short":"伸手偏短","jam":"暂时阻塞","combined":"偏短并阻塞"}
SIZE=128
ORIGIN=vec(STATION+.334,-.163,1.241)
SCALE=.405/SIZE
MASK=np.array([0,0,0,1,1,1],np.uint8)


def profile(index):
    # The five experiments in one block share initial body, cup and cabinet state.
    batch,index=divmod(index,5)
    order=KINDS if not batch else np.random.default_rng(4381+batch).permutation(KINDS)
    return 9400+(batch%600),str(order[index])


@lru_cache(maxsize=1)
def camera():
    # A fixed synthetic overhead sensor. Only the pads, the object and opaque
    # sliding door are included. The roof and wrist housing are outside the mask.
    m=copy.copy(counter())
    m.geom_group[:]=0
    for obj,g in (("pad0",3),("pad1",3),("drink",4),("panel",5)):
        m.geom_group[m.geom(obj).id]=g
    y,x=np.indices((SIZE,SIZE))
    rays=np.stack(((SIZE/2-y-.5)*SCALE,(SIZE/2-x-.5)*SCALE,
                   np.full_like(x,-.328,dtype=float)),axis=-1).reshape(-1,3)
    rays/=np.linalg.norm(rays,axis=1,keepdims=True)
    return m,np.ascontiguousarray(rays)


def photograph(w):
    m,rays=camera()
    ids=np.full(len(rays),-1,np.int32)
    distances=np.empty(len(rays))
    mj.mj_multiRay(m,w.d,ORIGIN,rays.ravel(),MASK,1,-1,ids,distances,len(rays),.59)
    img=np.empty((len(rays),3),np.uint8)
    img[:]=[241,236,219]
    yz={}
    for name,color in (("panel",[50,106,98]),("drink",[217,77,32]),("pad0",[12,100,185]),("pad1",[12,100,185])):
        selection=ids==m.geom(name).id
        img[selection]=color
        if np.any(selection):
            xs=ORIGIN[0]+rays[selection,0]*distances[selection]
            yz[name]=float((xs.min()+xs.max())*.5)
    offset=None
    if {"drink","pad0","pad1"}<=set(yz):
        offset=round(1000*(yz["drink"]-(yz["pad0"]+yz["pad1"])*.5),2)
    b=BytesIO()
    Image.fromarray(img.reshape(SIZE,SIZE,3)).save(b,format="PNG",compress_level=5)
    return base64.b64encode(b.getvalue()).decode(),offset


def observation(w):
    after,error=photograph(w)
    return dict(schema=VERSION,views=[w.before or after,after],
                gap=round(float(sum(w.d.qpos[32:34])*1000),2),
                offset=error,ratio=round(w.monitor.ratio,5),history=list(w.monitor.recent)[-14:])


class FingerTrial(Kitchen):
    def __init__(self,seed=0,policy="coach",*,lookup=True):
        if type(seed) is not int or not 0<=seed<=9999 or policy not in OPTIONS:raise ValueError("bad finger request")
        if frozen("home")["id"]!="protect_progress":raise RuntimeError("missing Flash plan")
        physical,condition=profile(seed)
        # Disable the stock post-lift retry. Each option has exactly one opportunity.
        super().__init__(physical,"once","kitchen-closed")
        self.seed=seed
        self.title="G1 夹稳了吗"
        self.objective="开柜夹杯，抬手前决定是否接管，放杯并关柜离场"
        self.challenge=TASK
        self.controller=policy
        self.lookup=lookup
        self.case=condition
        self.before=None
        self.reading=None
        self.measure_fingers=False
        self.monitor=FingerWatch()
        self.vote=None
        self.pick=None
        self.selection=None
        self.provenance=None
        self.pending_measure=False
        self.question_frame=None
        self.first=True
        if policy=="coach":self.answers=[]

    def find_cup(self):
        super().find_cup()
        if not self.terminal and self.case in ("short","combined"):
            # Faulty depth estimate at the planning boundary. No physical teleportation.
            self.proposal[0]-=.107
            self.begin_sequence(carry_sequence(self.proposal))

    def update(self):
        if self.stage=="line":self.measure_fingers=True
        if self.first and self.stage=="grip" and self.mode!="manual":
            self.first=False
            self.before=photograph(self)[0]
            ticks={"jam":30,"combined":30,"recovered":8}.get(self.case,0)
            if ticks:self.grip_until=max(self.grip_until,self.frame+ticks)
        if self.pending_measure and self.stage=="reach":
            self.pending_measure=False
            point=self.scan()
            if point is None:
                self.end(False,"复测没有找到杯子","柜内缺少可见杯面")
                return
            self.proposal=point.copy()
            self.begin_sequence(carry_sequence(point)[1:])
        super().update()

    def advance(self):
        if self.reading is not None and not self.selection and not self.terminal:
            raise ValueError("answer required")
        super().advance()
        if not self.terminal and self.reading is None and self.stage=="raise":
            self.reading=observation(self)
            self.question_frame=self.frame
            self.vote=votes().get(fingerprint(self.reading)) if self.lookup else None
            self.pick,self.provenance=decide(self.reading,"flash",self.vote)
            self.log("起杯前检查",f"双指间距 {self.reading['gap']:.1f} mm · 预测偏差 {self.reading['ratio']:.2f} 倍")
            if self.controller!="coach":
                action,reason=decide(self.reading,self.controller,self.vote)
                self.choose(action)
                self.log("选择 · "+LABELS[action],reason_text(reason))
        return self.terminal

    def choose(self,action):
        if (self.reading is None or self.selection or action not in CHOICES
                or self.stage!="raise" or self.frame!=self.question_frame):
            raise ValueError("choice does not belong to this state")
        self.selection=action
        if action=="hold":
            self.begin_sequence([("grip",18,self.proposal.copy(),.044,0.)]+self.parts)
        if action=="align":
            # Clear the original pose before acquiring a fresh segmented depth fix.
            self.regrips+=1
            self.pending_measure=True
            self.begin_sequence([("retry",19,self.proposal.copy(),.114,0.),
                       ("line",26,vec(STATION+.253,self.proposal[1],STOCK[2]),.114,0.),
                       ("reach",32,self.proposal.copy(),.114,0.)])
        self.log("本局干扰揭晓",LABEL[self.case],"system")

    def ask(self):
        if self.reading is None or self.selection:return
        r=self.reading
        return dict(id="fingers",title="这次可以直接抬手吗？",frame=self.frame,
                    info=f"间距 {r['gap']:.1f} mm，杯宽约 68 mm。闭爪结束时，手指预测偏差为阈值的 {r['ratio']:.2f} 倍。",
                    choices=LABELS,views=r["views"],offset=r["offset"],advice=self.vote,
                    recommendation=self.pick,reason=reason_text(self.provenance))

    def state(self):
        out=super().state()
        # Deliberately hide the injected fault bit. Give both players the same
        # optical evidence and measured gap. A manual trajectory may miss the cache.
        out["kitchen"].update(stuck=False,fingers=self.held if self.selection else False)
        out["finger"]=dict(phase="waiting" if not self.reading else "chosen" if self.selection else "ask",
                          action=self.selection,frame=self.question_frame,method=self.controller,
                          explanation=reason_text(self.provenance) if self.selection else "",
                          case=LABEL[self.case] if self.selection else "")
        return out


def reason_text(k):
    return {"agreed":"JEPA 预警后，两种选项顺序的 Fast-RUA 一致，动作通过检查。",
            "quiet":"JEPA 未超限，继续执行原动作。","veto":"建议与实测间距或杯位冲突，采用几何检查。",
            "disagree":"Fast-RUA 交换顺序后建议改变，采用几何检查。",
            "uncached":"没有完全匹配的离线记录，采用几何检查。",
            "constant":"始终执行同一动作。","geometry":"根据双指间距和俯视测距选择。",
            "gap":"只依据双指间距。","watch":"预测偏差超限时重新定位。"}[k]
