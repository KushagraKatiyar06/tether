"""The agent's only way to touch the world: five HTTP calls to the Tool Bridge."""
import os

import httpx

JOINTS = "shoulder_pan, shoulder_lift, elbow_flex, wrist_flex, wrist_roll, gripper"


def _tool(name, description, properties=None, required=None):
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": properties or {},
                       "required": required or [], "additionalProperties": False}}}


TOOLS = [
    _tool("get_arm_state", "Joint angles in radians, gripper open or closed, safety state, "
          "and whether the cube is on the green pad (cube_on_pad)."),
    _tool("move_to_pose",
          "Move the arm. Give EITHER joints (radians, any of: " + JOINTS + ") OR xyz "
          "(metres, in the robot base frame: x forward, y left, z up). Optional speed in rad/s.",
          {"joints": {"type": "object", "additionalProperties": {"type": "number"}},
           "xyz": {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3},
           "speed": {"type": "number"}}),
    _tool("set_gripper", "Open or close the gripper.",
          {"state": {"type": "string", "enum": ["open", "closed"]}}, ["state"]),
    _tool("pick_cube", "Pick up the cube wherever it is. Takes tens of seconds."),
    _tool("place_cube", "Place the held cube on the green target pad. Takes tens of seconds."),
]
NAMES = {t["function"]["name"] for t in TOOLS}


class BridgeClient:
    def __init__(self, timeout_s):
        self.url = os.environ.get("TETHER_BRIDGE_URL", "http://127.0.0.1:8765")
        self.headers = {"Authorization": f"Bearer {os.environ['TETHER_BRIDGE_TOKEN']}"}
        self.timeout_s = timeout_s

    def call_tool(self, name, args):
        """Always returns a dict the model can read; never raises on a bad reply."""
        if name not in NAMES:
            return {"ok": False, "error": f"unknown tool {name!r}; tools: {sorted(NAMES)}"}
        try:
            reply = httpx.post(f"{self.url}/tools/{name}", json=args, headers=self.headers,
                               timeout=self.timeout_s)
            body = reply.json()
        except (httpx.HTTPError, ValueError) as error:
            return {"ok": False, "error": f"bridge unreachable or sent a bad reply: {error}"}
        return body if "ok" in body or reply.is_success else {"ok": False, **body}
