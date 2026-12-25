"""Lane-local views of Studio's single-robot controllers.

Their original advance() methods also step MuJoCo. Here each controller writes
its own motors, and World.step() integrates all robots together. Keeping this
adapter separate preserves the source receipts for published Studio studies.
"""
from __future__ import annotations

import math
from types import SimpleNamespace

import mujoco as mj
import numpy as np

from ..locomotion import Walker
from ..quadruped import Quadruped


class Lane:
    def __init__(self, robot, model, data, prefix):
        # The original constructors initialise lane zero. Initialise their
        # private policy memory on scratch data so a reset never moves a rival.
        super().__init__(robot, model, mj.MjData(model))
        self.q = int(model.joint(prefix + "floating_base_joint").qposadr[0])
        self.v = int(model.joint(prefix + "floating_base_joint").dofadr[0])
        human = robot == "g1"
        base = "pelvis" if human else "base_link"
        actuator = "left_hip_pitch_joint" if human else "FL_hip"
        n = 23 if human else 12
        a, b = model.actuator(prefix + actuator).id, model.body(prefix + base).id
        # Studio's inference and heading methods read the root at xmat[1].
        self.d = SimpleNamespace(qpos=data.qpos[self.q:self.q+7+n],
                                 qvel=data.qvel[self.v:self.v+6+n],
                                 qfrc_bias=data.qfrc_bias[self.v:self.v+6+n],
                                 xmat=data.xmat[b-1:b+1], ctrl=data.ctrl[a:a+n])
        self.d.qpos[7:19] = self.home
        if human:
            self.d.qpos[19:] = self.arms
        else:
            self.d.ctrl[:] = self.home
        mj.mj_forward(model, data)


class G1(Lane, Walker):
    def command_step(self, cmd):
        self.command += np.clip(cmd-self.command, [-.065, -.055, -.115], [.065, .055, .115])

    def torques(self):
        d = self.d
        d.ctrl[:12] = self.kp*(self.goal-d.qpos[7:19]) - self.kd*d.qvel[6:18]
        d.ctrl[12:] = (self.arms-d.qpos[19:])*self.kpu - self.kdu*d.qvel[18:] + d.qfrc_bias[18:]


class Go2(Lane, Quadruped):
    def command_step(self, cmd):
        d = self.d
        self.command += np.clip(cmd-self.command, [-.074, -.064, -.127], [.074, .064, .127])
        angle = self.cycles * math.tau / 30.
        self.x[:3] = d.qvel[3:6]
        self.x[3:6] = -d.xmat[1, 6:9]
        self.x[6:9] = self.command
        self.x[9:11] = [math.sin(angle), math.cos(angle)] if self.command @ self.command >= .01 else [0., 0.]
        self.x[11:23] = d.qpos[7:] - self.home
        self.x[23:35] = d.qvel[6:]
        self.x[35:] = self.action
        self.action = self.net(self.x)
        d.ctrl[:] = self.home + .25*self.action
        self.cycles += 1
