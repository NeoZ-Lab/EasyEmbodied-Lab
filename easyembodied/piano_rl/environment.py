"""An SB3-compatible semi-Markov environment. One step per real, observable opportunity."""
from __future__ import annotations

import gymnasium as gym
import numpy as np

from .. import piano
from ..config import require
from .design import training_case, world
from .policy import FEATURES, Gate


class Recovery(gym.Env):
    """The trainer sees only the sparse observation. Scoring taps the simulator after actuation."""

    def __init__(self, train, base_dir, rank, workers, costs):
        self.train = train
        self.router = Gate(base_dir)
        self.rank, self.workers, self.costs = rank, workers, costs
        self.action_space = gym.spaces.Discrete(2)
        self.observation_space = gym.spaces.Box(-2., 2., shape=(len(FEATURES),), dtype=np.float32)
        self.seq = 0

    def _send(self, request):
        w = self.w
        w.requested = piano.presses(request)
        self.edits += int(w.requested != self.router.proposal)
        w.advance()

    def _seek(self):
        """Advance the original physical controller until the next sparse decision."""
        w = self.w
        while not w.terminal:
            require(w.frame < w.duration, "Unterminated G1 run")
            if self.boundary == w.frame:
                self._tally()
            self.obs = piano._sample(w)
            x = self.router.offer(self.obs)
            if x is not None:
                return x
            self._send(self.router.finish(self.obs))
        if self.boundary is not None:
            self._tally()
        return np.zeros(self.observation_space.shape, dtype=np.float32)

    def _tally(self):
        """Only contacts after this decision and inside the current slot earn reward."""
        self.components = dict(hit=self.w.hit - self.hits, extra=self.w.actual - self.edges
                               - (self.w.hit - self.hits),
                               timing_s=sum(self.w.deltas[self.hits:]) / 1000, edits=self.edits)
        self.boundary = None

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        if seed is not None:
            self.seq = 0
        self.index = self.seq * self.workers + self.rank
        self.seq += 1
        self.family, sequence, step, faults = training_case(self.train, self.index)
        self.router.reset()
        self.w = world(sequence, step, faults)
        self.boundary, self.edits = None, 0
        x = self._seek()
        require(not self.w.terminal, "No observable intervention in training episode")
        return x, {}

    def step(self, action):
        require(not self.w.terminal and self.action_space.contains(action), "Reset or use action 0/1")
        w = self.w
        self.hits, self.edges, self.edits = w.hit, w.actual, 0
        self.boundary = w.frame + self.obs.step - self.obs.phase
        self._send(self.router.finish(self.obs, int(action)))
        x = self._seek()
        require(self.boundary is None, "Repeated decision within one score slot")
        terms = dict(self.components, fall=int(w.fall))
        reward = sum(self.costs[name] * z for name, z in terms.items())
        # The learner receives only x and reward. These post-transition fields audit coverage.
        info = dict(index=self.index, family=self.family, terms=terms)
        if w.terminal:
            info.update(end=w.frame, tp=w.hit, fp=w.actual-w.hit, fn=w.count-w.hit)
        return x, reward, bool(w.terminal), False, info
