from pathlib import Path

import numpy as np
import pytest
import yaml

from arm_sim.intruder import IntruderPath
from arm_sim.sim_core import SimCore

ROOT = Path(__file__).resolve().parents[4]
CONFIG = yaml.safe_load((ROOT / "config/sim.yaml").read_text())


@pytest.fixture
def core():
    return SimCore(ROOT / CONFIG["model_path"], {**CONFIG, "cube_jitter_m": 0.0})


def test_setpoint_respects_speed_cap(core):
    core.set_command(["shoulder_pan"], [1.0], [0.5])
    previous = core.setpoint.copy()
    for _ in range(100):
        core.step()
        assert np.all(np.abs(core.setpoint - previous) <= 0.5 * core.dt + 1e-12)
        previous = core.setpoint.copy()
    assert core.setpoint[0] == pytest.approx(0.5 * 100 * core.dt)


def test_arm_reaches_target(core):
    core.set_command(["shoulder_pan"], [0.5], [1.0])
    core.step(round(2.0 / core.dt))
    assert core.joint_state()[0][0] == pytest.approx(0.5, abs=0.02)


def test_target_is_clamped_to_joint_limit(core):
    core.set_command(["shoulder_pan"], [99.0], [1.0])
    assert core.target[0] == pytest.approx(core.model.actuator_ctrlrange[0][1])


def test_default_speed_used_when_velocity_empty(core):
    core.set_command(["shoulder_pan"], [0.5], [], default_speed=0.8)
    assert core.speed[0] == 0.8


@pytest.mark.parametrize("names, positions, velocities", [
    (["elbow"], [0.1], [0.5]),
    (["shoulder_pan"], [0.1, 0.2], [0.5]),
    (["shoulder_pan"], [float("nan")], [0.5]),
    (["shoulder_pan"], [0.1], [-1.0]),
    ([], [], []),
])
def test_bad_command_is_rejected_and_changes_nothing(core, names, positions, velocities):
    with pytest.raises(ValueError):
        core.set_command(names, positions, velocities)
    assert not core.target.any() and not core.speed.any()


def test_reset_restores_arm_cube_and_intruder(core):
    home_cube = core.cube_pose()[0]
    core.set_command(["shoulder_pan"], [1.0], [1.0])
    core.data.qpos[core._cube_qpos] += 0.1
    core.intruder.command("enter")
    core.step(200)
    core.reset()
    assert core.cube_pose()[0] == pytest.approx(home_cube)
    assert not core.joint_state()[0].any() and not core.target.any()
    assert core.intruder.travelled == 0.0


def test_reset_jitter_stays_in_range():
    core = SimCore(ROOT / CONFIG["model_path"], {**CONFIG, "cube_jitter_m": 0.02})
    home = SimCore(ROOT / CONFIG["model_path"], CONFIG).cube_pose()[0]
    core.reset()
    offset = core.cube_pose()[0] - home
    assert np.any(offset[:2]) and np.all(np.abs(offset[:2]) <= 0.02) and offset[2] == 0


def test_cube_rests_on_table(core):
    core.step(500)
    assert core.cube_pose()[0][2] == pytest.approx(0.0125, abs=0.001)


def test_intruder_walks_in_and_out():
    path = IntruderPath([(0, 0, 0), (1, 0, 0), (1, 1, 0)], speed_mps=1.0)
    path.command("enter")
    assert path.advance(1.5) == pytest.approx((1, 0.5, 0))
    assert path.advance(5) == pytest.approx((1, 1, 0))
    path.command("toggle")
    assert path.advance(5) == pytest.approx((0, 0, 0))
    path.command("enter")
    path.advance(0.5)
    path.command("halt")
    assert path.advance(5) == pytest.approx(path.position())
    assert path.travelled == pytest.approx(0.5)
    path.command("jump")
    assert path.position() == pytest.approx((1, 1, 0))
    path.command("exit")
    assert path.advance(0.5) == pytest.approx((1, 0.5, 0))
    with pytest.raises(ValueError):
        path.command("teleport")
