import pytest
from conftest import LIMITS

from tether_bridge.validation import Rejected, check_joints, check_speed


def test_in_range_is_accepted():
    check_joints({"shoulder_lift": 1.0, "gripper": 0.0}, LIMITS)
    check_speed(1.0, LIMITS)
    check_speed(None, LIMITS)


@pytest.mark.parametrize("joints, message", [
    ({"shoulder_lift": 2.9}, "shoulder_lift=2.9 rad exceeds max 1.74533 rad"),
    ({"shoulder_pan": -3.0}, "below min"),
    ({"elbow": 0.1}, "unknown joint"),
    ({}, "empty"),
    ({"elbow_flex": float("nan")}, "not a finite number"),
])
def test_bad_joints(joints, message):
    with pytest.raises(Rejected, match=message):
        check_joints(joints, LIMITS)


@pytest.mark.parametrize("speed", [2.0, 0.0, -1.0, float("inf")])
def test_bad_speed(speed):
    with pytest.raises(Rejected):
        check_speed(speed, LIMITS)
