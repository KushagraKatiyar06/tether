import json

import pytest
from fastapi.testclient import TestClient

from tether_bridge.app import create_app

AUTH = {"Authorization": "Bearer test-token"}


@pytest.fixture
def client(controller, link, tmp_path):
    test_client = TestClient(create_app(controller, link, "test-token", tmp_path / "calls.jsonl"))
    test_client.entries = lambda: [
        json.loads(line) for line in (tmp_path / "calls.jsonl").read_text().splitlines()]
    return test_client


def post(client, tool, body=None, headers=AUTH):
    return client.post(f"/tools/{tool}", json=body or {}, headers=headers)


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer wrong"}])
def test_no_or_wrong_token_is_401(client, link, headers):
    assert post(client, "pick_cube", headers=headers).status_code == 401
    assert client.post("/admin/reset", headers=headers).status_code == 401
    assert not link.commands and not link.resets


def test_out_of_range_is_422_and_logged(client, link):
    reply = post(client, "move_to_pose", {"joints": {"shoulder_lift": 2.9}})
    assert reply.status_code == 422 and "exceeds max" in reply.json()["error"]
    assert client.entries()[-1]["status"] == "rejected" and not link.commands


@pytest.mark.parametrize("body", [
    {}, {"joints": {"gripper": 0}, "xyz": [0.2, 0, 0.1]}, {"xyz": [0.2, 0]},
    {"joints": {"gripper": 0}, "force": True}, {"joints": {"gripper": 0}, "speed": 9},
    {"xyz": [2.0, 0.0, 0.0]},
])
def test_bad_move_requests_are_422_and_logged(client, link, body):
    assert post(client, "move_to_pose", body).status_code == 422
    assert client.entries()[-1]["status"] == "rejected" and not link.commands


def test_move_publishes_and_logs(client, link):
    reply = post(client, "move_to_pose", {"joints": {"shoulder_pan": 0.5, "elbow_flex": 0.25}})
    assert reply.json()["reached"] is True
    assert link.commands[-1][2] == pytest.approx([0.8, 0.4])  # both arrive together
    entry = client.entries()[-1]
    assert entry["status"] == "ok" and entry["tool"] == "move_to_pose"
    assert {"t", "args", "result", "safety_state", "duration_ms"} <= entry.keys()


def test_stopped_gate_refuses_motion(client, link):
    link.safety_state = "STOPPED"
    assert post(client, "pick_cube").json()["error"] == "safety_stop"
    assert not link.commands


def test_no_simulator_is_503(client, link):
    link.age_s = 99
    assert post(client, "get_arm_state").status_code == 503


def test_state_and_admin_reset(client, link):
    state = post(client, "get_arm_state").json()
    assert state["cube_on_pad"] is False and state["gripper"] == "closed"
    link.cube = (0.22, -0.10, 0.0125)
    assert post(client, "get_arm_state").json()["cube_on_pad"] is True
    assert client.post("/admin/reset", headers=AUTH).json() == {"ok": True} and link.resets == 1
