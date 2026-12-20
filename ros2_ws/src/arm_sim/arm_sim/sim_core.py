"""MuJoCo simulation logic with no ROS imports, so it can be unit-tested on its own."""
import math

import mujoco
import numpy as np

from arm_sim.intruder import IntruderPath


class SimCore:
    """Commands set a target and a speed cap per joint. Each physics step moves an
    internal setpoint towards the target by at most speed x dt, and the model's
    position actuators follow the setpoint. Capping speed here lets the safety
    gate slow the arm down just by rewriting the command."""

    def __init__(self, model_path, config):
        self.model = mujoco.MjModel.from_xml_path(str(model_path))
        self.model.opt.timestep = config["timestep_s"]
        self.data = mujoco.MjData(self.model)
        self.camera = config["camera"]
        self.cube_jitter = config["cube_jitter_m"]
        self.rng = np.random.default_rng(config["seed"])
        self.intruder = IntruderPath(config["intruder_path"], config["intruder_speed_mps"])

        m = self.model
        self.joint_names = [m.actuator(i).name for i in range(m.nu)]
        joints = [m.joint(name) for name in self.joint_names]
        self._qpos = np.array([j.qposadr[0] for j in joints])
        self._qvel = np.array([j.dofadr[0] for j in joints])
        self._cube_qpos = m.joint("cube_free").qposadr[0]
        self._mocap = m.body("intruder").mocapid[0]
        self._renderer = None
        self.reset(jitter=False)

    @property
    def dt(self):
        return self.model.opt.timestep

    def set_command(self, names, positions, velocities=None, default_speed=None):
        """Accept a whole command or none of it. Targets are clamped to joint limits."""
        speeds = list(velocities) if velocities else [default_speed] * len(names)
        if not names or len(positions) != len(names) or len(speeds) != len(names):
            raise ValueError("name, position and velocity must have matching lengths")
        unknown = sorted(set(names) - set(self.joint_names))
        if unknown:
            raise ValueError(f"unknown joints: {', '.join(unknown)}")
        if any(v is None or not math.isfinite(v) or v < 0 for v in speeds):
            raise ValueError("speeds must be finite and not negative")
        if not all(math.isfinite(p) for p in positions):
            raise ValueError("positions must be finite")
        for name, position, speed in zip(names, positions, speeds):
            i = self.joint_names.index(name)
            low, high = self.model.actuator_ctrlrange[i]
            self.target[i] = min(max(position, low), high)
            self.speed[i] = speed

    def step(self, count=1):
        for _ in range(count):
            limit = self.speed * self.dt
            self.setpoint += np.clip(self.target - self.setpoint, -limit, limit)
            self.data.ctrl[:] = self.setpoint
            self.data.mocap_pos[self._mocap] = self.intruder.advance(self.dt)
            mujoco.mj_step(self.model, self.data)

    def joint_state(self):
        return self.data.qpos[self._qpos].copy(), self.data.qvel[self._qvel].copy()

    def cube_pose(self):
        """Position (x, y, z) and orientation quaternion (w, x, y, z), ground truth."""
        start = self._cube_qpos
        return self.data.qpos[start:start + 3].copy(), self.data.qpos[start + 3:start + 7].copy()

    def reset(self, jitter=True):
        mujoco.mj_resetData(self.model, self.data)
        if jitter and self.cube_jitter > 0:
            xy = self.rng.uniform(-self.cube_jitter, self.cube_jitter, 2)
            self.data.qpos[self._cube_qpos:self._cube_qpos + 2] += xy
        self.setpoint = self.data.qpos[self._qpos].copy()
        self.target = self.setpoint.copy()
        self.speed = np.zeros(len(self.joint_names))
        self.intruder.reset()
        self.data.mocap_pos[self._mocap] = self.intruder.position()
        mujoco.mj_forward(self.model, self.data)

    def render(self):
        """RGB image from the overhead camera. Call from one thread only (OpenGL)."""
        if self._renderer is None:
            self._renderer = mujoco.Renderer(
                self.model, self.camera["height"], self.camera["width"])
        self._renderer.update_scene(self.data, self.camera["name"])
        return self._renderer.render()

    def close(self):
        if self._renderer is not None:
            self._renderer.close()
            self._renderer = None
