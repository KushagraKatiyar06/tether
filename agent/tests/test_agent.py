import httpx
import pytest
import yaml
from openai import APIStatusError

from tether_agent import tools
from tether_agent.llm import OpenAICompatibleProvider, Reply, ToolCall
from tether_agent.loop import run_task

CONFIG = yaml.safe_load(open("config/agent.yaml"))


class FakeProvider:
    """Plays back prepared replies; records what the loop sent."""

    def __init__(self, *replies):
        self.replies, self.seen = list(replies), []

    def complete(self, messages, tools):
        self.seen.append([dict(m) for m in messages])
        return self.replies.pop(0)


def call(name, **args):
    return Reply("", [ToolCall(f"id-{name}", name, args)],
                 {"role": "assistant", "tool_calls": [{"id": f"id-{name}"}]})


def run(provider, results, **overrides):
    queue, calls = list(results), []

    def call_tool(name, args):
        calls.append((name, args))
        return queue.pop(0) if queue else {"ok": True}

    sleeps = []
    outcome = run_task("do it", provider, tools.TOOLS, call_tool, {**CONFIG, **overrides},
                       sleep=sleeps.append, log=lambda *_: None)
    return outcome, calls, sleeps


def test_answer_without_tools():
    outcome, calls, _ = run(FakeProvider(Reply("done", tokens=7)), [])
    assert (outcome.answer, outcome.stopped, outcome.tokens, calls) == ("done", "answered", 7, [])


def test_tool_result_goes_back_with_its_call_id():
    provider = FakeProvider(call("pick_cube"), Reply("picked"))
    outcome, calls, _ = run(provider, [{"ok": True, "cube_lifted": True}])
    assert calls == [("pick_cube", {})]
    last = provider.seen[1][-1]
    assert last["role"] == "tool" and last["tool_call_id"] == "id-pick_cube"
    assert '"cube_lifted": true' in last["content"] and outcome.answer == "picked"


def test_stops_after_max_steps():
    outcome, _, _ = run(FakeProvider(*[call("get_arm_state")] * 20), [], max_steps=3)
    assert (outcome.stopped, outcome.steps) == ("max_steps", 3)


def test_stops_on_repeated_errors():
    errors = [{"ok": False, "error": "bad"}] * 5
    outcome, calls, _ = run(FakeProvider(*[call("set_gripper")] * 5), errors)
    assert outcome.stopped == "repeated_errors" and len(calls) == CONFIG["max_consecutive_errors"]


def test_a_success_resets_the_error_count():
    results = [{"ok": False}, {"ok": False}, {"ok": True}, {"ok": False}, {"ok": False}]
    outcome, _, _ = run(FakeProvider(*[call("get_arm_state")] * 5, Reply("end")), results)
    assert outcome.stopped == "answered"


def test_safety_stop_waits_then_gives_up():
    stop = [{"ok": False, "error": "safety_stop"}] * 10
    outcome, _, sleeps = run(FakeProvider(*[call("pick_cube")] * 10), stop,
                             max_consecutive_errors=99)
    assert outcome.stopped == "safety"
    assert sleeps == [CONFIG["safety_wait_s"]] * CONFIG["max_safety_waits"]


def test_unknown_tool_is_reported_not_raised(monkeypatch):
    monkeypatch.setenv("TETHER_BRIDGE_TOKEN", "t")
    result = tools.BridgeClient(5).call_tool("rm_rf", {})
    assert result["ok"] is False and "unknown tool" in result["error"]


def test_unreachable_bridge_is_reported_not_raised(monkeypatch):
    monkeypatch.setenv("TETHER_BRIDGE_TOKEN", "t")

    def refuse(*_a, **_k):
        raise httpx.ConnectError("refused")
    monkeypatch.setattr(httpx, "post", refuse)
    assert "unreachable" in tools.BridgeClient(5).call_tool("get_arm_state", {})["error"]


def test_bridge_errors_pass_through(monkeypatch):
    monkeypatch.setenv("TETHER_BRIDGE_TOKEN", "t")
    reply = httpx.Response(422, json={"ok": False, "error": "x exceeds max"})
    monkeypatch.setattr(httpx, "post", lambda *a, **k: reply)
    assert tools.BridgeClient(5).call_tool("move_to_pose", {}) == {"ok": False, "error": "x exceeds max"}


def test_tool_schemas_are_valid_and_match_the_bridge():
    assert tools.NAMES == {"get_arm_state", "move_to_pose", "set_gripper", "pick_cube", "place_cube"}
    for tool in tools.TOOLS:
        assert tool["function"]["parameters"]["type"] == "object"


class FlakyClient:
    def __init__(self, *failures):
        self.failures, self.calls = list(failures), 0
        self.chat = self
        self.completions = self

    def create(self, **_):
        self.calls += 1
        if self.failures:
            raise self.failures.pop(0)
        message = type("M", (), {"content": "ok", "tool_calls": None,
                                 "model_dump": lambda self, **k: {"role": "assistant"}})()
        return type("R", (), {"choices": [type("C", (), {"message": message})()],
                              "usage": type("U", (), {"total_tokens": 5})()})()


def status_error(code, text="x"):
    response = httpx.Response(code, json={"error": text}, request=httpx.Request("POST", "http://x"))
    return APIStatusError(text, response=response, body=None)


@pytest.fixture
def provider(monkeypatch):
    for key, value in {"TETHER_LLM_MODEL": "m", "TETHER_LLM_BASE_URL": "http://x/v1",
                       "TETHER_LLM_API_KEY": "k"}.items():
        monkeypatch.setenv(key, value)
    waits = []
    made = OpenAICompatibleProvider(CONFIG["llm"], sleep=waits.append)
    made.waits = waits
    return made


def test_rate_limit_is_retried_with_growing_waits(provider):
    provider.client = FlakyClient(status_error(429), status_error(503))
    assert provider.complete([], []).content == "ok"
    assert provider.client.calls == 3 and provider.waits == [2.0, 4.0]


def test_exhausted_budget_is_not_retried(provider):
    provider.client = FlakyClient(status_error(429, "Budget has been exceeded"))
    with pytest.raises(APIStatusError):
        provider.complete([], [])
    assert provider.client.calls == 1


def test_bad_request_is_not_retried(provider):
    provider.client = FlakyClient(status_error(400))
    with pytest.raises(APIStatusError):
        provider.complete([], [])
    assert provider.client.calls == 1
