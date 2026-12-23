"""Passive recovery check driven solely by the policy's gripper command and measured aperture."""
from dataclasses import dataclass

CHECK=30
SAMPLES=10
STRIDE=5
SLIP=10.
OPEN=67.
NEAR=15.
TOOLS=("redraw","inspect","back")
PROTOCOL=dict(stride=STRIDE,check=CHECK,samples=SAMPLES,slip=SLIP,open=OPEN,near=NEAR,tools=list(TOOLS),
              horizon=220,description="First loss with sustained close, original controller runs for 30 more steps. "
              "Only if no close commanded in 10 steps and gap above 67 mm: measure, redraw or retreat. "
              "RUA vote both orders, disagreement keeps the untouched policy. No forced reset.")


@dataclass(frozen=True)
class Gripper:
    t:int
    mm:float
    requested:float


def detect(stream):
    """Consume only a stream of (tick, measured finger gap, commanded grip), in temporal order."""
    recent=[]
    loss=None
    for i,p in enumerate(stream):
        if i!=p.t:raise ValueError("nonconsecutive sample")
        recent.append(p)
        if len(recent)>SAMPLES+1:recent.pop(0)
        if i==0 or i%STRIDE:continue
        if loss is None:
            prev=recent[-STRIDE-1]
            if (prev.mm<NEAR and p.mm-prev.mm>=SLIP and all(x.requested>0 for x in recent[-STRIDE:])):
                loss=i
        elif i==loss+CHECK:
            opened=all(z.requested<0 for z in recent[-SAMPLES:])
            return dict(loss=loss,at=i,trigger=bool(opened and p.mm>OPEN),opened=opened,gap=p.mm,
                        reason="still_open" if opened and p.mm>OPEN else "no_persistent_open")
    return dict(loss=loss,at=None,trigger=False,reason="ended" if loss is not None else "no_loss")


def measure(rows):
    return detect(Gripper(i,r["gap"],r["command"][-1] if i else 0.) for i,r in enumerate(rows))
