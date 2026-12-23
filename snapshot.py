"""Native in-process branch points for the pinned LIBERO Spatial + Panda OSC environment."""
from copy import deepcopy
import hashlib
import random

import mujoco
import numpy as np


INTEGRATION = mujoco.mjtState.mjSTATE_INTEGRATION


def physics(sim):
    native = sim.env.env.sim
    return native.model._model, native.data._data


def state_vector(sim):
    model, data = physics(sim)
    state = np.empty(mujoco.mj_stateSize(model, INTEGRATION), dtype=np.float64)
    mujoco.mj_getState(model, data, state, INTEGRATION)
    return state


def fingerprint(sim):
    return hashlib.sha256(state_vector(sim).tobytes()).hexdigest()


def fields(obj, names):
    return deepcopy({k: getattr(obj, k) for k in names})


def apply_fields(obj, values):
    vars(obj).update(deepcopy(values))


class Snapshot:
    """Restore the exact solver, controller, observation buffers and random streams.

    Bound to one live environment. The portable representation uses the original
    action history to reconstruct Python-side state without deserializing objects.
    """
    def __init__(self, sim):
        env = sim.env.env
        bot, = env.robots
        self.sim = sim
        self.state = state_vector(sim)
        self.digest = hashlib.sha256(self.state.tobytes()).hexdigest()
        self.episode = fields(sim, ("t", "elapsed", "index", "done", "plan", "seed", "obs"))
        self.env = fields(env, ("timestep", "cur_time", "done", "_obs_cache"))
        self.controller = fields(bot.controller, vars(bot.controller).keys() - {"sim"})
        self.robot = fields(bot, [k for k in vars(bot) if k.startswith("recent_")] + ["torques"])
        self.grip = fields(bot.gripper, ["current_action"])
        self.sensors = {name: fields(sensor, ("_time_since_last_sample", "_current_delay",
                                              "_current_observed_value", "_sampled"))
                        for name, sensor in env._observables.items()}
        model, _ = physics(sim)
        self.scene = {k: getattr(model, k).copy() for k in
                      ("site_rgba", "geom_rgba", "cam_pos", "cam_quat")}
        self.random, self.numpy = random.getstate(), np.random.get_state()

    def restore(self):
        sim = self.sim
        env = sim.env.env
        bot, = env.robots
        model, data = physics(sim)
        for key, value in self.scene.items():
            getattr(model, key)[:] = value
        mujoco.mj_setState(model, data, self.state, INTEGRATION)
        mujoco.mj_forward(model, data)
        # Forward computes derived quantities but can touch solver warm starts.
        mujoco.mj_setState(model, data, self.state, INTEGRATION)
        apply_fields(sim, self.episode)
        apply_fields(env, self.env)
        apply_fields(bot.controller, self.controller)
        apply_fields(bot, self.robot)
        apply_fields(bot.gripper, self.grip)
        for key, values in self.sensors.items():
            apply_fields(env._observables[key], values)
        np.random.set_state(self.numpy)
        random.setstate(self.random)
        if fingerprint(sim) != self.digest:
            raise RuntimeError("MuJoCo integration state mismatch after restoration")

    def save(self, file, applied, **arrays):
        if len(applied) != self.episode["t"]:
            raise ValueError("One applied action per completed control step required")
        np.savez_compressed(file, integration=self.state, seed=self.episode["seed"],
                            task=self.sim.task, size=self.sim.size, horizon=self.sim.horizon,
                            scripted=self.episode["plan"] is not None,
                            applied=np.asarray(applied, dtype=np.float64).reshape(-1, 7),
                            sha256=self.digest, **arrays)


def replay_state(sim, file):
    """Load an archived branch into a new process on exactly the same stack."""
    with np.load(file, allow_pickle=False) as saved:
        if (sim.task, sim.size, sim.horizon) != (str(saved["task"]), int(saved["size"]), int(saved["horizon"])):
            raise ValueError("Simulator and archive differ")
        obs = sim.reset(int(saved["seed"]), scripted=bool(saved["scripted"]))
        for action in saved["applied"]:
            obs = sim.step_external(action, "恢复前缀")
        if fingerprint(sim) != str(saved["sha256"]) or not np.array_equal(state_vector(sim), saved["integration"]):
            raise RuntimeError("Archived physics could not be reproduced. Refusing to fork")
        return obs
