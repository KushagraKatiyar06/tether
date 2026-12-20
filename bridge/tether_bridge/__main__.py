"""Start the bridge:  python -m tether_bridge   (after `source scripts/env.sh`)."""
import os
from pathlib import Path

import uvicorn
import yaml

from tether_bridge.app import create_app
from tether_bridge.controller import Controller
from tether_bridge.kinematics import Kinematics
from tether_bridge.ros_client import RosLink


def main():
    token = os.environ.get("TETHER_BRIDGE_TOKEN")
    if not token:
        raise SystemExit("Set TETHER_BRIDGE_TOKEN first, e.g. "
                         "export TETHER_BRIDGE_TOKEN=$(openssl rand -hex 24)")
    root = Path(os.environ["TETHER_ROOT"])
    config = yaml.safe_load((root / "config/bridge.yaml").read_text())
    limits = yaml.safe_load((root / "config/limits.yaml").read_text())
    link = RosLink(config["command_topic"], config["safety_heartbeat_max_s"])
    kinematics = Kinematics(root / config["model_path"], config["ik"])
    controller = Controller(link, kinematics, config, limits)
    app = create_app(controller, link, token, root / config["log_path"],
                     root / config["safety_log_path"], config["dashboard"])
    try:
        uvicorn.run(app, **config["server"])
    finally:
        link.close()


if __name__ == "__main__":
    main()
