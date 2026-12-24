"""Read-only measurements around the archived Panda controller and its JEPA monitor."""
from collections import deque

from .arm import Manipulate
from .common import DT


class ObservedPanda(Manipulate):
    """Keep acquisition times and uncensored scores outside the frozen prompt format."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.estimate_tick = None
        self.raw_recent = deque(maxlen=60)

    def advance(self):
        if self.terminal:
            return self.terminal
        estimate, image = self.est, self.optic
        result = super().advance()
        # Scans follow integration, but precede the frame increment. The displayed
        # camera updates less often than the estimator. Neither clock is a label.
        if self.est is not estimate:
            self.estimate_tick = round(self.d.time / DT) if self.est is not None else None
        if self.optic is not image and self.optic:
            self.optic["capture_tick"] = round(self.d.time / DT)
        if self.monitor is not None and self.monitor.score is not None:
            self.raw_recent.append(self.monitor.score / self.monitor.limit)
        return result

    def packet(self, *, log_since=0):
        out = super().packet(log_since=log_since)
        if "forecast" in out:
            out["forecast"]["raw_recent"] = list(self.raw_recent)
        return out
