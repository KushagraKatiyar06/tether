"""The safety rules as a plain class: no ROS, no clock of its own (time is passed in).

NORMAL  -> SLOWED   when the intruder is near the danger zone
any     -> STOPPED  when the intruder is inside it, or when vision data stops arriving
STOPPED -> SLOWED/NORMAL, SLOWED -> NORMAL   only after clear_time_s of continuous clearance
It starts STOPPED: with no camera data yet, "safe" must not be assumed.
"""
from dataclasses import dataclass, field

NORMAL, SLOWED, STOPPED = "NORMAL", "SLOWED", "STOPPED"


@dataclass
class Transition:
    old: str
    new: str
    reason: str


@dataclass
class Action:
    """What the node must do with a command: publish `command`, or reject it."""
    accepted: bool
    command: dict | None = None     # {"name", "position", "velocity"}
    reason: str = ""


@dataclass
class SafetyStateMachine:
    clear_time_s: float
    vision_timeout_s: float
    slowed_speed: float
    state: str = STOPPED
    last_zone_at: float | None = None
    occupied: bool = True
    near: bool = True
    clear_since: float | None = None
    last_command: dict | None = field(default=None, repr=False)

    # --- inputs -------------------------------------------------------------
    def update_zone(self, occupied, near, now):
        self.last_zone_at, self.occupied, self.near = now, occupied, near
        return self._evaluate(now, "zone")

    def tick(self, now):
        return self._evaluate(now, "tick")

    def _evaluate(self, now, source):
        if self.last_zone_at is None or now - self.last_zone_at > self.vision_timeout_s:
            self.clear_since = None
            return self._move(STOPPED, "vision_timeout" if self.last_zone_at else "no_vision_yet")
        if self.occupied:
            self.clear_since = None
            return self._move(STOPPED, "occupied")
        # Not occupied. "Clear" means the zone this state is waiting on is empty.
        if self.state == STOPPED:
            self.clear_since = self.clear_since if self.clear_since is not None else now
            if now - self.clear_since >= self.clear_time_s:
                return self._move(SLOWED if self.near else NORMAL, "clear")
        elif self.state == SLOWED:
            if self.near:
                self.clear_since = None
            else:
                self.clear_since = self.clear_since if self.clear_since is not None else now
                if now - self.clear_since >= self.clear_time_s:
                    return self._move(NORMAL, "clear")
        elif self.near:  # NORMAL
            return self._move(SLOWED, "near")
        return None

    def _move(self, new, reason):
        if new == self.state:
            return None
        old, self.state, self.clear_since = self.state, new, None
        return Transition(old, new, reason)

    # --- commands -----------------------------------------------------------
    def filter_command(self, name, position, velocity):
        command = {"name": list(name), "position": list(position), "velocity": list(velocity)}
        if self.state == STOPPED:
            return Action(False, reason="safety_stop")
        self.last_command = command
        return Action(True, self.capped(command))

    def capped(self, command):
        """The command as it may run in the current state."""
        if self.state != SLOWED:
            return command
        speeds = command["velocity"] or [self.slowed_speed] * len(command["name"])
        return {**command, "velocity": [min(v, self.slowed_speed) for v in speeds]}

    def resend_after(self, transition):
        """On a change of state: the command to republish, or None to hold position."""
        if transition.new == STOPPED or self.last_command is None:
            return None
        return self.capped(self.last_command)
