import pytest

from safety_gate.state_machine import NORMAL, SLOWED, STOPPED, SafetyStateMachine

CLEAR, NEAR, OCCUPIED = (False, False), (False, True), (True, True)


def feed(machine, zone, start, end, step=0.1):
    """Send `zone` every `step` seconds; return the transitions seen."""
    seen, t = [], start
    while t <= end + 1e-9:
        change = machine.update_zone(*zone, now=t)
        if change:
            seen.append((round(t, 2), change.old, change.new, change.reason))
        t += step
    return seen


@pytest.fixture
def normal():
    machine = SafetyStateMachine(2.0, 0.5, 0.2)
    feed(machine, CLEAR, 0.0, 2.5)
    assert machine.state == NORMAL
    return machine


def test_starts_stopped_until_vision_is_clear_for_the_clear_time():
    machine = SafetyStateMachine(2.0, 0.5, 0.2)
    assert machine.state == STOPPED
    assert feed(machine, CLEAR, 0.0, 1.9) == []
    assert feed(machine, CLEAR, 2.0, 2.0) == [(2.0, STOPPED, NORMAL, "clear")]


def test_normal_to_slowed_when_near(normal):
    assert feed(normal, NEAR, 3.0, 3.0) == [(3.0, NORMAL, SLOWED, "near")]


def test_any_state_to_stopped_immediately_when_occupied(normal):
    assert feed(normal, OCCUPIED, 3.0, 3.0) == [(3.0, NORMAL, STOPPED, "occupied")]
    slowed = SafetyStateMachine(2.0, 0.5, 0.2)
    feed(slowed, CLEAR, 0, 2.5), feed(slowed, NEAR, 3, 3)
    assert feed(slowed, OCCUPIED, 3.1, 3.1) == [(3.1, SLOWED, STOPPED, "occupied")]


def test_stopped_recovers_only_after_two_clear_seconds(normal):
    feed(normal, OCCUPIED, 3.0, 4.0)
    assert feed(normal, CLEAR, 4.1, 5.9) == []
    assert feed(normal, CLEAR, 6.0, 6.2)[0][1:] == (STOPPED, NORMAL, "clear")


def test_stopped_goes_to_slowed_if_still_near(normal):
    feed(normal, OCCUPIED, 3.0, 4.0)
    assert feed(normal, NEAR, 4.1, 6.2)[0][1:] == (STOPPED, SLOWED, "clear")


def test_reoccupying_restarts_the_clear_timer(normal):
    feed(normal, OCCUPIED, 3.0, 4.0)
    feed(normal, CLEAR, 4.1, 5.5)
    feed(normal, OCCUPIED, 5.6, 5.6)
    assert feed(normal, CLEAR, 5.7, 7.5) == []
    assert feed(normal, CLEAR, 7.6, 7.8)[0][1:] == (STOPPED, NORMAL, "clear")


def test_slowed_returns_to_normal_after_clear_time(normal):
    feed(normal, NEAR, 3.0, 4.0)
    assert feed(normal, CLEAR, 4.1, 5.9) == []
    assert feed(normal, CLEAR, 6.1, 6.2)[0][1:] == (SLOWED, NORMAL, "clear")


def test_near_again_restarts_the_slowed_timer(normal):
    feed(normal, NEAR, 3.0, 4.0)
    feed(normal, CLEAR, 4.1, 5.5)
    feed(normal, NEAR, 5.6, 5.6)
    assert feed(normal, CLEAR, 5.7, 7.5) == []


def test_vision_timeout_stops_the_arm(normal):
    assert normal.tick(2.5 + 0.4) is None
    change = normal.tick(2.5 + 0.6)
    assert (change.old, change.new, change.reason) == (NORMAL, STOPPED, "vision_timeout")


def test_recovery_after_a_timeout_needs_the_full_clear_time(normal):
    normal.tick(4.0)
    assert normal.state == STOPPED
    assert feed(normal, CLEAR, 10.0, 11.9) == []
    assert feed(normal, CLEAR, 12.0, 12.1)[0][1:] == (STOPPED, NORMAL, "clear")


def test_a_timeout_restarts_a_clear_count_in_progress(normal):
    feed(normal, OCCUPIED, 3.0, 3.0)
    feed(normal, CLEAR, 3.1, 4.0)       # counting towards 2 s
    normal.tick(5.0)                    # camera went quiet: count must not survive
    assert feed(normal, CLEAR, 6.0, 7.5) == []


def test_normal_passes_commands_unchanged(normal):
    action = normal.filter_command(["a"], [1.0], [0.9])
    assert action.accepted and action.command["velocity"] == [0.9]


def test_slowed_caps_speed_and_fills_in_missing_speeds(normal):
    feed(normal, NEAR, 3.0, 3.0)
    assert normal.filter_command(["a", "b"], [1, 2], [0.9, 0.1]).command["velocity"] == [0.2, 0.1]
    assert normal.filter_command(["a"], [1], []).command["velocity"] == [0.2]


def test_stopped_rejects_commands_and_remembers_the_last_accepted(normal):
    normal.filter_command(["a"], [1.0], [0.9])
    feed(normal, OCCUPIED, 3.0, 3.0)
    action = normal.filter_command(["a"], [5.0], [0.9])
    assert not action.accepted and action.reason == "safety_stop"
    assert normal.last_command["position"] == [1.0]


def test_resend_after_each_transition(normal):
    normal.filter_command(["a"], [1.0], [0.9])
    slowing = feed(normal, NEAR, 3.0, 3.0) and normal.state
    assert slowing == SLOWED
    from safety_gate.state_machine import Transition
    assert normal.resend_after(Transition(NORMAL, SLOWED, "near"))["velocity"] == [0.2]
    assert normal.resend_after(Transition(SLOWED, STOPPED, "occupied")) is None
    assert SafetyStateMachine(2, 0.5, 0.2).resend_after(Transition(STOPPED, NORMAL, "clear")) is None
