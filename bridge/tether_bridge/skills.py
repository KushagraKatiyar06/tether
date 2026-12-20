"""pick_cube and place_cube as lists of waypoints. Pure: nothing moves here."""
from dataclasses import dataclass

import numpy as np

from tether_bridge.kinematics import DOWN
from tether_bridge.validation import Rejected


@dataclass
class Step:
    name: str
    joints: dict | None = None   # arm joint targets, or None for a gripper step
    gripper: str | None = None   # a key of the gripper config, e.g. "open_above_rad"
    speed: float = 0.0


def cube_yaw(quaternion):
    w, x, y, z = quaternion
    return float(np.arctan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z)))


def _closing_axis(kin, xyz, yaw):
    """Pick the cube face to close across: the one needing the least wrist roll."""
    best = None
    for quarter in range(4):
        angle = yaw + quarter * np.pi / 2
        axis = np.array([np.cos(angle), np.sin(angle), 0.0])
        q = kin.solve(xyz, approach=DOWN, closing=axis)
        if q is not None:
            roll = abs(q[kin.names.index("wrist_roll")])
            if best is None or roll < best[0]:
                best = (roll, axis, q)
    if best is None:
        raise Rejected(f"cannot reach {np.round(xyz, 3).tolist()} with the gripper pointing down")
    return best[1], best[2]


def _column(kin, bottom, yaw, config):
    """Waypoints in a straight vertical line, from approach height down to `bottom`."""
    axis, q = _closing_axis(kin, bottom, yaw)
    poses = [q]
    for i in range(1, config["descent_steps"] + 1):
        xyz = bottom + [0, 0, config["approach_height_m"] * i / config["descent_steps"]]
        q = kin.solve(xyz, seed_q=q, approach=DOWN, closing=axis)
        if q is None:
            raise Rejected(f"cannot reach {np.round(xyz, 3).tolist()} above the target")
        poses.append(q)
    return [dict(zip(kin.names, map(float, p))) for p in reversed(poses)]


def _moves(label, poses, speed):
    return [Step(label, joints=p, speed=speed) for p in poses]


def pick_plan(kin, cube_position, cube_quaternion, config):
    column = _column(kin, np.array(cube_position, float), cube_yaw(cube_quaternion), config)
    fast, careful = config["speed_rad_s"], config["careful_speed_rad_s"]
    return [Step("open", gripper="open_rad"),
            *_moves("above cube", column[:1], fast),
            *_moves("descend", column[1:], careful),
            Step("close", gripper="closed_rad"),
            *_moves("lift", column[-2::-1], careful)]


def place_plan(kin, pad_position, resting_height, config):
    bottom = np.array([pad_position[0], pad_position[1],
                       resting_height + config["release_clearance_m"]])
    column = _column(kin, bottom, 0.0, config)
    fast, careful = config["speed_rad_s"], config["careful_speed_rad_s"]
    return [*_moves("above pad", column[:1], fast),
            *_moves("descend", column[1:], careful),
            Step("open", gripper="open_above_rad"),
            *_moves("lift", column[-2::-1], careful)]
