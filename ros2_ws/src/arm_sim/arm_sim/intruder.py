"""Scripted intruder: a point that walks a list of waypoints inwards, or back out."""
import math


class IntruderPath:
    """waypoints[0] is outside the workspace; waypoints[-1] is the deepest point."""

    def __init__(self, waypoints, speed_mps):
        if len(waypoints) < 2 or speed_mps <= 0:
            raise ValueError("intruder needs at least 2 waypoints and a positive speed")
        self.waypoints = [tuple(map(float, p)) for p in waypoints]
        self.speed = float(speed_mps)
        self.lengths = [math.dist(a, b) for a, b in zip(self.waypoints, self.waypoints[1:])]
        self.total = sum(self.lengths)
        self.reset()

    def reset(self):
        self.travelled = 0.0
        self.heading_in = False

    def command(self, word):
        if word not in ("enter", "exit", "toggle"):
            raise ValueError(f"unknown intruder command {word!r}; use enter, exit or toggle")
        self.heading_in = not self.heading_in if word == "toggle" else word == "enter"

    def advance(self, dt):
        """Move for dt seconds and return the new position."""
        step = self.speed * dt if self.heading_in else -self.speed * dt
        self.travelled = min(max(self.travelled + step, 0.0), self.total)
        return self.position()

    def position(self):
        remaining = self.travelled
        for (a, b), length in zip(zip(self.waypoints, self.waypoints[1:]), self.lengths):
            if remaining <= length and length > 0:
                f = remaining / length
                return tuple(x + f * (y - x) for x, y in zip(a, b))
            remaining -= length
        return self.waypoints[-1]
