"""Limit checks against limits.yaml. Pure functions; a problem comes back as a message."""
import math


def check_speed(speed, limits):
    if speed is None:
        return
    if not math.isfinite(speed) or speed <= 0:
        raise Rejected(f"speed={speed} rad/s must be a positive number")
    if speed > limits["max_speed"]:
        raise Rejected(f"speed={speed} rad/s exceeds max {limits['max_speed']} rad/s")


def check_joints(joints, limits):
    if not joints:
        raise Rejected("joints is empty")
    known = limits["joints"]
    for name, value in joints.items():
        if name not in known:
            raise Rejected(f"unknown joint {name!r}; known joints: {', '.join(known)}")
        low, high = known[name]["min"], known[name]["max"]
        if not math.isfinite(value):
            raise Rejected(f"{name}={value} is not a finite number")
        if value < low:
            raise Rejected(f"{name}={value} rad is below min {low} rad")
        if value > high:
            raise Rejected(f"{name}={value} rad exceeds max {high} rad")


class Rejected(ValueError):
    """The request is not allowed. The message is meant for the caller."""
