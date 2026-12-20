import numpy as np
from conftest import CONFIG

from tether_bridge.kinematics import DOWN
from tether_bridge.skills import pick_plan, place_plan


def test_round_trip_on_20_random_reachable_poses(kinematics):
    rng = np.random.default_rng(1)
    for _ in range(20):
        q = rng.uniform(kinematics.low, kinematics.high)
        target = kinematics.forward(q)[0]
        solved = kinematics.solve(target)
        assert solved is not None, f"no solution for {target}"
        assert np.linalg.norm(kinematics.forward(solved)[0] - target) < 0.005
        assert np.all(solved >= kinematics.low) and np.all(solved <= kinematics.high)


def test_unreachable_target_gives_none(kinematics):
    assert kinematics.solve((2.0, 0.0, 0.0)) is None


def test_grasp_pose_points_down_and_square_to_the_cube(kinematics):
    closing = np.array([0.0, 1.0, 0.0])
    q = kinematics.solve((0.22, 0.1, 0.0125), approach=DOWN, closing=closing)
    rotation = kinematics.forward(q)[1]
    assert rotation[:, 0] @ DOWN > np.cos(0.1) and rotation[:, 2] @ closing > np.cos(0.1)


def test_plans_cover_the_whole_jittered_start_area(kinematics):
    for x in (0.20, 0.24):
        for y in (0.08, 0.12):
            plan = pick_plan(kinematics, (x, y, 0.0125), (1, 0, 0, 0), CONFIG["skills"])
            assert [s.name for s in plan].count("close") == 1
    place_plan(kinematics, (0.22, -0.10, 0.001), 0.0125, CONFIG["skills"])
