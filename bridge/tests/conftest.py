from pathlib import Path

import pytest
import yaml

from tether_bridge.controller import Controller, Snapshot
from tether_bridge.kinematics import Kinematics

ROOT = Path(__file__).resolve().parents[2]
CONFIG = yaml.safe_load((ROOT / "config/bridge.yaml").read_text())
LIMITS = yaml.safe_load((ROOT / "config/limits.yaml").read_text())


class FakeLink:
    """A robot that arrives wherever it is told, instantly. No ROS."""

    def __init__(self):
        self.positions = {name: 0.0 for name in LIMITS["joints"]}
        self.cube = (0.22, 0.10, 0.0125)
        self.safety_state, self.age_s = "UNKNOWN", 0.0
        self.commands, self.resets = [], 0
        self.frame = None

    def latest_frame(self):
        return self.frame

    def snapshot(self):
        return Snapshot(dict(self.positions), {n: 0.0 for n in self.positions}, self.age_s,
                        self.cube, (1.0, 0.0, 0.0, 0.0), self.safety_state)

    def publish(self, names, positions, speeds):
        self.commands.append((list(names), list(positions), list(speeds)))
        self.positions.update(zip(names, positions))

    def reset(self):
        self.resets += 1


@pytest.fixture(scope="session")
def kinematics():
    return Kinematics(ROOT / CONFIG["model_path"], CONFIG["ik"])


@pytest.fixture
def link():
    return FakeLink()


@pytest.fixture
def controller(link, kinematics):
    return Controller(link, kinematics, CONFIG, LIMITS, sleep=lambda _: None)
