"""Shared helper for the M5 measurement scripts: a ROS node that watches the system."""
import time

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image, JointState
from std_msgs.msg import String
from tether_interfaces.msg import ZoneStatus


def stamp_s(stamp):
    return stamp.sec + stamp.nanosec * 1e-9


class Probe(Node):
    def __init__(self, want_images=False):
        super().__init__("probe")
        self.joints, self.safety, self.zone, self.image = None, None, None, None
        self.on_image = None   # optional callback(msg) for each debug image
        self.events = []   # ("zone"|"safety"|"joints", wall time received, raw clock, payload)
        self.create_subscription(JointState, "/joint_states", self._joints, 50)
        self.create_subscription(String, "/safety_state", self._safety, 10)
        self.create_subscription(ZoneStatus, "/zone_occupancy", self._zone, 10)
        if want_images:
            self.create_subscription(Image, "/vision_monitor/debug_image", self._image, 1)
        self.cmd = self.create_publisher(JointState, "/arm_cmd", 10)
        self.intruder_pub = self.create_publisher(String, "/sim/intruder", 10)

    @staticmethod
    def _now():
        return time.time(), time.clock_gettime(time.CLOCK_MONOTONIC_RAW)

    def _joints(self, m):
        self.joints = m
        self.events.append(("joints", *self._now(), m))

    def _safety(self, m):
        self.safety = m.data
        self.events.append(("safety", *self._now(), m.data))

    def _zone(self, m):
        self.zone = m
        self.events.append(("zone", *self._now(), m))

    def _image(self, m):
        self.image = m
        if self.on_image:
            self.on_image(m)

    def spin_until(self, condition, timeout_s):
        end = time.monotonic() + timeout_s
        while time.monotonic() < end:
            rclpy.spin_once(self, timeout_sec=0.01)
            if condition():
                return True
        return False

    def spin_for(self, seconds):
        self.spin_until(lambda: False, seconds)

    def speed(self):
        return max((abs(v) for v in self.joints.velocity), default=0.0) if self.joints else 0.0

    def command(self, positions, speed):
        message = JointState()
        message.header.stamp = self.get_clock().now().to_msg()
        message.name, message.position = list(positions), [float(p) for p in positions.values()]
        message.velocity = [float(speed)] * len(positions)
        self.cmd.publish(message)

    def intruder(self, word):
        self.intruder_pub.publish(String(data=word))
