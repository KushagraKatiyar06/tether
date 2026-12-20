"""Forward and inverse kinematics on a private, never-stepped copy of the model."""
import mujoco
import numpy as np

DOWN = np.array([0.0, 0.0, -1.0])


class Kinematics:
    """Poses refer to the grasp point: where the middle of a held cube sits."""

    def __init__(self, model_path, config):
        self.model = mujoco.MjModel.from_xml_path(str(model_path))
        self.data = mujoco.MjData(self.model)
        self.config = config
        self.names = list(config["arm_joints"])
        joints = [self.model.joint(n) for n in self.names]
        self.qpos = np.array([j.qposadr[0] for j in joints])
        self.dof = np.array([j.dofadr[0] for j in joints])
        self.low = np.array([j.range[0] for j in joints])
        self.high = np.array([j.range[1] for j in joints])
        self.site = self.model.site("gripperframe").id
        self.body = self.model.site_bodyid[self.site]

    def geom(self, name):
        """World position and half-size of a fixed scene object, e.g. the target pad."""
        geom = self.model.geom(name)
        mujoco.mj_forward(self.model, self.data)
        return self.data.geom_xpos[geom.id].copy(), geom.size.copy()

    def forward(self, q):
        """Grasp point position and site rotation matrix for the arm joint angles q."""
        self.data.qpos[self.qpos] = q
        mujoco.mj_kinematics(self.model, self.data)
        mujoco.mj_comPos(self.model, self.data)
        rotation = self.data.site_xmat[self.site].reshape(3, 3)
        point = self.data.site_xpos[self.site] + rotation @ self.config["grasp_offset"]
        return point.copy(), rotation.copy()

    def _solve_from(self, q, target, approach, closing):
        jacp, jacr = np.zeros((3, self.model.nv)), np.zeros((3, self.model.nv))
        for _ in range(self.config["max_iterations"]):
            point, rotation = self.forward(q)
            errors, rows = [target - point], []
            mujoco.mj_jac(self.model, self.data, jacp, jacr, point, self.body)
            rows.append(jacp[:, self.dof])
            angle = 0.0
            # fingers extend along the site's x axis; the jaws close along its z axis
            for axis, wanted in ((rotation[:, 0], approach), (rotation[:, 2], closing)):
                if wanted is None:
                    continue
                cross = np.cross(axis, wanted)
                angle = max(angle, np.arctan2(np.linalg.norm(cross), axis @ wanted))
                errors.append(0.1 * cross)  # 0.1 m/rad weighs angles against metres
                rows.append(0.1 * jacr[:, self.dof])
            if (np.linalg.norm(errors[0]) < self.config["position_tolerance_m"] / 3
                    and angle < self.config["angle_tolerance_rad"] / 3):
                break
            jac, error = np.vstack(rows), np.concatenate(errors)
            damping = self.config["damping"] ** 2 * np.eye(len(error))
            step = jac.T @ np.linalg.solve(jac @ jac.T + damping * 0.01, error)
            q = np.clip(q + np.clip(step, -0.2, 0.2), self.low, self.high)
        good = (np.linalg.norm(target - self.forward(q)[0]) <= self.config["position_tolerance_m"]
                and angle <= self.config["angle_tolerance_rad"])
        return q if good else None

    def solve(self, xyz, seed_q=None, approach=None, closing=None):
        """Joint angles that reach xyz (and the given axis directions), or None."""
        target = np.asarray(xyz, dtype=float)
        rng = np.random.default_rng(self.config["seed"])
        start = np.zeros(len(self.names)) if seed_q is None else np.asarray(seed_q, float)
        for _ in range(self.config["restarts"]):
            found = self._solve_from(start.copy(), target, approach, closing)
            if found is not None:
                return found
            start = rng.uniform(self.low, self.high)
        return None
