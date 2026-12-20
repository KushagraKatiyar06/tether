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


@pytest.fixture
def dash(controller, link, tmp_path):
    (tmp_path / "events.jsonl").write_text("".join(
        json.dumps({"t": i, "event": "transition", "to": "STOPPED"}) + "\n" for i in range(30)) + "{half")
    settings = {"jpeg_quality": 80, "events": 20, "calls": 10}
    app = create_app(controller, link, "test-token", tmp_path / "calls.jsonl",
                     tmp_path / "events.jsonl", settings)
    return TestClient(app)


def test_dashboard_page_is_static_and_holds_no_data(dash):
    page = dash.get("/dashboard")
    assert page.status_code == 200 and "tether" in page.text and "test-token" not in page.text


@pytest.mark.parametrize("path", ["/frame.jpg", "/logs/recent"])
def test_dashboard_data_needs_the_token(dash, path):
    assert dash.get(path).status_code == 401
    assert dash.get(path, headers={"Authorization": "Bearer wrong"}).status_code == 401


def test_recent_logs_are_trimmed_and_skip_a_half_written_line(dash, link):
    link.safety_state = "SLOWED"
    post(dash, "get_arm_state")
    data = dash.get("/logs/recent", headers=AUTH).json()
    assert data["safety_state"] == "SLOWED"
    assert [e["t"] for e in data["events"]] == list(range(10, 30))   # last 20
    call = data["tool_calls"][-1]
    assert call["tool"] == "get_arm_state" and "result" not in call and "args" not in call


def test_frame_is_a_jpeg_or_503(dash, link):
    assert dash.get("/frame.jpg", headers=AUTH).status_code == 503
    link.frame = (4, 2, bytes(range(24)))
    reply = dash.get("/frame.jpg", headers=AUTH)
    assert reply.status_code == 200 and reply.content[:2] == b"\xff\xd8"
    assert reply.headers["content-type"] == "image/jpeg"
