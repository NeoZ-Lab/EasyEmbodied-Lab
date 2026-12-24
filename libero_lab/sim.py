"""Headless LIBERO Spatial with scripted or external control."""
import ctypes as ct
import os
import runpy
import sys

from paths import DATA
SOURCE = DATA / "deps/LIBERO"
LIBERO = SOURCE / "libero/libero"


def _software_device():
    """Find Mesa software by its EGL extension, even on a multi-GPU host."""
    egl = ct.CDLL("libEGL.so.1")
    egl.eglGetProcAddress.restype = ct.c_void_p
    query = egl.eglGetProcAddress(b"eglQueryDevicesEXT")
    describe = egl.eglGetProcAddress(b"eglQueryDeviceStringEXT")
    if not query or not describe:
        raise RuntimeError("EGL_EXT_device_enumeration unavailable")
    enumerate_devices = ct.CFUNCTYPE(ct.c_uint, ct.c_int, ct.c_void_p, ct.c_void_p)(query)
    extensions = ct.CFUNCTYPE(ct.c_char_p, ct.c_void_p, ct.c_int)(describe)
    devices, count = (ct.c_void_p * 64)(), ct.c_int()
    enumerate_devices(len(devices), devices, ct.byref(count))
    for idx in range(count.value):
        names = extensions(devices[idx], 0x3055) or b""  # EGL_EXTENSIONS
        if b"EGL_MESA_device_software" in names.split():
            return str(idx)
    raise RuntimeError("No Mesa software EGL device, check libegl-mesa0 and libgl1-mesa-dri")


def _configure():
    if not (DATA / "config/libero/config.yaml").is_file():
        raise RuntimeError("Missing LIBERO configuration. Run ./lab setup")
    sys.path.insert(0, str(SOURCE))
    os.environ.update(
        LIBERO_CONFIG_PATH=str(DATA / "config/libero"),
        NUMBA_CACHE_DIR=str(DATA / "cache/numba"),
        XDG_CACHE_HOME=str(DATA / "cache"),
        MPLCONFIGDIR=str(DATA / "cache/mpl"),
        TMPDIR=str(DATA / "tmp"),
        MUJOCO_GL="egl",
        PYOPENGL_PLATFORM="egl",
        OPENBLAS_NUM_THREADS="1",
        OMP_NUM_THREADS="1",
    )
    renderer = os.getenv("EMBODIED_RENDERER", "cpu")
    if renderer not in ("cpu", "nvidia"):
        raise ValueError("EMBODIED_RENDERER must be cpu or nvidia")
    if renderer == "cpu":
        os.environ.update(
            CUDA_VISIBLE_DEVICES="",
            LIBGL_ALWAYS_SOFTWARE="1",
            __EGL_VENDOR_LIBRARY_FILENAMES="/usr/share/glvnd/egl_vendor.d/50_mesa.json",
        )
        os.environ.setdefault("LP_NUM_THREADS", "4")
        os.environ["MUJOCO_EGL_DEVICE_ID"] = _software_device()


_configure()

import mujoco
import numpy as np
from libero.libero.envs import OffScreenRenderEnv

TASKS = runpy.run_path(str(LIBERO / "benchmark/libero_suite_task_map.py"))["libero_task_map"]["libero_spatial"]
OPEN = np.array([0., 0., 0., 0., 0., 0., -1.])


def _state(obs):
    """End effector xyz, OpenPI axis-angle from xyzw, two finger joint values."""
    quat = obs["robot0_eef_quat"]
    w = np.clip(quat[3], -1., 1.)
    den = np.sqrt(1 - w*w)
    angle = np.zeros(3) if den < 1e-10 else quat[:3] * (2*np.arccos(w)/den)
    return np.concatenate([obs["robot0_eef_pos"], angle, obs["robot0_gripper_qpos"]]).tolist()


def _plan(obs):
    # Pinch the near edge of the bowl. Positions are simulator ground truth.
    pick = obs["akita_black_bowl_1_pos"] + [0., -.04, .022]
    drop = obs["plate_1_pos"] + [0., -.04, .082]
    high = pick + [0., 0., .16]
    return [
        ("接近目标", pick + [0., 0., .135], -1., 45, False),
        ("下降对准", pick, -1., 28, False),
        ("闭合夹爪", pick, 1., 10, True),
        ("提起黑碗", high, 1., 40, False),
        ("移至盘子上方", np.array([drop[0], drop[1], high[2]]), 1., 55, False),
        ("下降放置", drop, 1., 35, False),
        ("松开夹爪", drop, -1., 10, True),
        ("抬起回撤", drop + [0., 0., .15], -1., 30, False),
    ]


class Simulation:
    """One environment per process. Construct, advance and close on the same thread."""
    horizon = 220
    hz = 20

    def __init__(self, seed=0, task_id=5, size=256, *, layout="standard"):
        if not 0 <= task_id < len(TASKS) or not 0 <= seed < 50 or not 64 <= size <= 512:
            raise ValueError("Expected task_id 0..9, seed 0..49 and size 64..512.")
        from libero_lab.pro_layout import inputs, provenance, task_name
        self.seed, self.task, self.size = seed, task_name(task_id,layout), size
        self.layout = layout
        self.base_task = task_name(task_id)
        self.layout_fields = {}
        self.instruction = TASKS[task_id].replace("_", " ")
        if layout=="swap":
            bddl, self.initial_states = inputs(task_id)
            self.layout_fields = dict(layout_info=provenance(task_id))
        else:
            bddl = LIBERO / "bddl_files/libero_spatial" / (TASKS[task_id] + ".bddl")
            self.initial_states = np.load(DATA / "datasets" / f"{self.task}.npy", allow_pickle=False)
        self.done = True
        self.env = OffScreenRenderEnv(
            bddl_file_name=str(bddl),
            camera_heights=size, camera_widths=size, hard_reset=False, control_freq=self.hz,
        )
        # Optional lower-cost preview. Camera directions and the physics remain unchanged.
        if os.getenv("EMBODIED_FAST_PREVIEW", "1") == "1":
            scene = self.env.sim._render_context_offscreen.scn
            scene.flags[mujoco.mjtRndFlag.mjRND_SHADOW] = 0
            scene.flags[mujoco.mjtRndFlag.mjRND_REFLECTION] = 0

    def _snapshot(self, action, phase, success):
        def image(key):
            return np.ascontiguousarray(self.obs[key][::-1, ::-1])
        return dict(front=image("agentview_image"), wrist=image("robot0_eye_in_hand_image"),
                    state=_state(self.obs), action=action.tolist(), step=self.t, phase=phase,
                    success=bool(success), done=self.done)

    def reset(self, seed=None, *, scripted=True):
        if self.env is None:
            raise RuntimeError("Environment already closed")
        if seed is not None:
            if not isinstance(seed, int) or not 0 <= seed < len(self.initial_states):
                raise ValueError("seed must be an integer from 0 through 49")
            self.seed = seed
        self.env.seed(0)
        # The upstream wrapper swallows every error in a while loop. Retry
        # known placement errors only, and let infrastructure problems surface.
        from robosuite.utils.errors import RandomizationError
        for attempt in range(10):
            try:
                self.env.env.reset()
                break
            except RandomizationError:
                if attempt == 9:
                    raise
        self.obs = self.env.set_init_state(self.initial_states[self.seed].copy())
        for _ in range(10):
            self.obs, _, _, _ = self.env.step(OPEN.tolist())
        self.t = self.index = self.elapsed = 0
        self.done = False
        self.plan = _plan(self.obs) if scripted else None
        return self._snapshot(OPEN, "准备就绪", False)

    def scripted_action(self):
        if self.plan is None:
            raise RuntimeError("Scripted controller disabled")
        if self.done:
            raise RuntimeError("Call reset() before advancing the simulation")
        phase, target, grip, limit, hold = self.plan[self.index]
        delta = target - self.obs["robot0_eef_pos"]
        # OSC_POSE translates a unit command to 5 cm, cap each 3D increment at 33 mm.
        move = delta * (.033 / max(np.linalg.norm(delta), .033)) / .05
        action = np.concatenate((move, [0., 0., 0., grip]))
        return action, phase

    def step(self):
        return self.step_external(*self.scripted_action())

    def step_external(self, action, phase):
        if self.done:
            raise RuntimeError("Episode ended")
        action = np.asarray(action, dtype=np.float64)
        if action.shape != (7,) or not np.isfinite(action).all():
            raise ValueError("Expected seven finite OSC action components")
        action = np.clip(action, -1., 1.)
        self.obs, _, success, _ = self.env.step(action.tolist())
        self.t += 1
        if self.plan is not None:
            _, target, _, limit, hold = self.plan[self.index]
            self.elapsed += 1
            reached = np.linalg.norm(target - self.obs["robot0_eef_pos"]) < .005
            if self.elapsed >= limit or (not hold and reached):
                self.index += 1
                self.elapsed = 0
        exhausted = self.plan is not None and self.index == len(self.plan)
        self.done = bool(success or self.t >= self.horizon or exhausted)
        return self._snapshot(action, phase, success)

    def close(self):
        if self.env is not None:
            self.env.close()
            self.env = None
            self.done = True


def _check():
    """Run the simulator independently of the web and recording services."""
    import argparse
    import hashlib
    import json
    import time
    from OpenGL import GL

    cli = argparse.ArgumentParser(description="LIBERO Spatial double-camera smoke test")
    cli.add_argument("--task-id", type=int, default=5, choices=range(len(TASKS)))
    cli.add_argument("--seeds", type=int, nargs="+", default=[0])
    cli.add_argument("--size", type=int, default=256)
    args = cli.parse_args()
    simulation = Simulation(seed=args.seeds[0], task_id=args.task_id, size=args.size)
    try:
        renderer = GL.glGetString(GL.GL_RENDERER).decode()
        hashes = {}
        for seed in args.seeds:
            start = time.monotonic()
            obs = simulation.reset(seed)
            digest = hashlib.sha256()
            steps = 0
            while True:
                if obs["step"] != steps or steps > simulation.horizon:
                    raise RuntimeError("Invalid control step")
                if len(obs["state"]) != 8 or len(obs["action"]) != 7 or not np.isfinite(
                    obs["state"] + obs["action"]
                ).all():
                    raise RuntimeError("Invalid state or action")
                for view in ("front", "wrist"):
                    frame = obs[view]
                    if frame.shape != (args.size, args.size, 3) or frame.dtype != np.uint8:
                        raise RuntimeError(f"Invalid {view} frame")
                    digest.update(frame)
                digest.update(np.asarray(obs["state"], dtype=np.float64).tobytes())
                if obs["done"]:
                    break
                obs = simulation.step()
                steps += 1
            checksum = digest.hexdigest()
            if seed in hashes and hashes[seed] != checksum:
                raise RuntimeError(f"Nonidentical repeated run for seed {seed}")
            hashes[seed] = checksum
            print(json.dumps({
                "task": simulation.task, "seed": seed, "steps": steps,
                "success": obs["success"], "state_and_image_sha256": checksum,
                "seconds_with_reset": round(time.monotonic() - start, 3), "renderer": renderer,
            }), flush=True)
    finally:
        simulation.close()


if __name__ == "__main__":
    _check()
