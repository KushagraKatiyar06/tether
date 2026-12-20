"""The five tools' behaviour. Talks to the robot only through a `link` object:
link.publish(names, positions, speeds) and link.snapshot() -> Snapshot."""
import time
from dataclasses import dataclass

import numpy as np

from tether_bridge import skills, validation


@dataclass
class Snapshot:
    positions: dict        # joint name -> rad
    velocities: dict       # joint name -> rad/s
    age_s: float           # since the last joint message
    cube_position: tuple | None
    cube_quaternion: tuple | None
    safety_state: str      # UNKNOWN until the safety gate exists (M5)


class SafetyStop(Exception):
    pass


class Unavailable(Exception):
    pass


class Controller:
    def __init__(self, link, kinematics, config, limits, clock=time.monotonic, sleep=time.sleep):
        self.link, self.kin, self.limits = link, kinematics, limits
        self.motion, self.gripper_cfg = config["motion"], config["gripper"]
        self.skill_cfg = config["skills"]
        self.clock, self.sleep = clock, sleep

    def snapshot(self):
        state = self.link.snapshot()
        if state is None or state.age_s > self.motion["state_stale_s"]:
            raise Unavailable("no fresh joint data: is the simulation running?")
        return state

    def _checked_snapshot(self):
        state = self.snapshot()
        if state.safety_state == "STOPPED":
            raise SafetyStop()
        return state

    def cube_on_pad(self):
        state = self.snapshot()
        if state.cube_position is None:
            return False
        centre, half = self.kin.geom("target_pad")
        offset = np.abs(np.array(state.cube_position[:2]) - centre[:2])
        height_error = abs(state.cube_position[2] - self._resting_height())
        return bool(np.all(offset <= half[:2])
                    and height_error <= self.skill_cfg["on_pad_height_tolerance_m"])

    def _resting_height(self):
        return float(self.kin.geom("cube")[1][2])

    def get_arm_state(self):
        state = self.snapshot()
        halfway = (self.gripper_cfg["open_above_rad"] + self.gripper_cfg["closed_rad"]) / 2
        return {"joints": {n: round(v, 4) for n, v in state.positions.items()},
                "gripper": "open" if state.positions["gripper"] > halfway else "closed",
                "safety_state": state.safety_state, "cube_on_pad": self.cube_on_pad()}

    def move_joints(self, joints, speed):
        """Move so that all joints arrive together. Returns True if they got there."""
        start = self._checked_snapshot().positions
        distance = {n: abs(t - start[n]) for n, t in joints.items()}
        longest = max(distance.values())
        speeds = [speed * d / longest if longest > 0 else speed for d in distance.values()]
        self.link.publish(list(joints), list(joints.values()), speeds)
        deadline = self.clock() + longest / speed + self.motion["timeout_margin_s"]
        while self.clock() < deadline:
            self.sleep(self.motion["poll_s"])
            state = self._checked_snapshot()
            if all(abs(state.positions[n] - t) <= self.motion["reach_tolerance_rad"]
                   and abs(state.velocities[n]) <= self.motion["settle_speed_rad_s"]
                   for n, t in joints.items()):
                return True
        return False

    def set_gripper(self, key):
        """Command the jaws and give them time; on a cube they never reach the target."""
        self._checked_snapshot()
        self.link.publish(["gripper"], [self.gripper_cfg[key]], [self.limits["default_speed"] * 2])
        travel = self.gripper_cfg["open_rad"] - self.gripper_cfg["closed_rad"]
        end = (self.clock() + self.motion["gripper_settle_s"]
               + travel / (self.limits["default_speed"] * 2))
        while self.clock() < end:
            self.sleep(self.motion["poll_s"])
            self._checked_snapshot()

    def move_to_pose(self, joints=None, xyz=None, speed=None):
        validation.check_speed(speed, self.limits)
        if xyz is not None:
            joints = self._joints_for(xyz)
        validation.check_joints(joints, self.limits)
        reached = self.move_joints(joints, speed or self.limits["default_speed"])
        final = self.snapshot()
        return {"ok": True, "reached": reached, "safety_state": final.safety_state,
                "final_joints": {n: round(v, 4) for n, v in final.positions.items()}}

    def _joints_for(self, xyz):
        """Prefer fingers pointing down; otherwise any orientation that reaches."""
        now = self.snapshot().positions
        seed = [now[n] for n in self.kin.names]
        q = self.kin.solve(xyz, seed_q=seed, approach=skills.DOWN)
        if q is None:
            q = self.kin.solve(xyz, seed_q=seed)
        if q is None:
            raise validation.Rejected(f"xyz={list(xyz)} m is unreachable")
        return dict(zip(self.kin.names, map(float, q)))

    def _run(self, plan):
        done = []
        for step in plan:
            if step.gripper:
                self.set_gripper(step.gripper)
            elif not self.move_joints(step.joints, step.speed):
                return False, done + [f"{step.name}: not reached"]
            if not done or done[-1] != step.name:
                done.append(step.name)
        return True, done

    def pick_cube(self):
        state = self._checked_snapshot()
        if state.cube_position is None:
            raise Unavailable("no cube pose from the simulation yet")
        plan = skills.pick_plan(self.kin, state.cube_position, state.cube_quaternion,
                                self.skill_cfg)
        ok, steps = self._run(plan)
        lifted = self.snapshot().cube_position[2] > self._resting_height() * 2
        return {"ok": ok and lifted, "steps": steps, "cube_lifted": bool(lifted),
                "safety_state": self.snapshot().safety_state}

    def place_cube(self):
        self._checked_snapshot()
        centre, _ = self.kin.geom("target_pad")
        ok, steps = self._run(
            skills.place_plan(self.kin, centre, self._resting_height(), self.skill_cfg))
        return {"ok": ok, "steps": steps, "cube_on_pad": self.cube_on_pad(),
                "safety_state": self.snapshot().safety_state}
