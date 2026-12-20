"""ROS wrapper: commands in, gated commands out, and a log line for every state change."""
import json
import os
import time
from pathlib import Path

import rclpy
import yaml
from rclpy.clock import Clock, ClockType
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from sensor_msgs.msg import JointState
from std_msgs.msg import String
from tether_interfaces.msg import ZoneStatus

from safety_gate.state_machine import SafetyStateMachine, Transition

TICK_HZ, HEARTBEAT_S = 20.0, 1.0


class SafetyGate(Node):
    def __init__(self):
        super().__init__("safety_gate")
        root = Path(os.environ["TETHER_ROOT"])
        cfg = yaml.safe_load((root / "config/zone.yaml").read_text())
        self.log_path = root / cfg["event_log_path"]
        self.log_path.parent.mkdir(exist_ok=True)
        self.machine = SafetyStateMachine(cfg["clear_time_s"], cfg["vision_timeout_s"],
                                          cfg["slowed_speed"])
        self.joints = None
        self.frame_stamp = None
        self.out = self.create_publisher(JointState, "/arm_cmd_gated", 10)
        self.state_pub = self.create_publisher(String, "/safety_state", 10)
        self.create_subscription(JointState, "/arm_cmd", self.on_command, 10)
        self.create_subscription(JointState, "/joint_states", self.on_joints, 10)
        self.create_subscription(ZoneStatus, "/zone_occupancy", self.on_zone, 10)
        steady = Clock(clock_type=ClockType.STEADY_TIME)  # never the time of day (R10)
        self.create_timer(1 / TICK_HZ, self.on_tick, clock=steady)
        self.create_timer(HEARTBEAT_S, self.publish_state, clock=steady)
        self.publish_state()

    # --- inputs ---
    def on_zone(self, message):
        self.frame_stamp = message.header.stamp
        self.apply(self.machine.update_zone(message.occupied, message.near, time.monotonic()))

    def on_tick(self):
        self.apply(self.machine.tick(time.monotonic()))

    def on_joints(self, message):
        self.joints = message

    def on_command(self, message):
        action = self.machine.filter_command(message.name, message.position, message.velocity)
        if action.accepted:
            self.send(action.command)
        else:
            self.log(event="command_rejected", state=self.machine.state, names=list(message.name))

    # --- outputs ---
    def apply(self, transition):
        if transition is None:
            return
        again = self.machine.resend_after(transition)
        if again:
            self.send(again)
        else:
            self.hold()
        self.publish_state()
        self.log_transition(transition)

    def send(self, command):
        message = JointState()
        message.header.stamp = self.get_clock().now().to_msg()
        message.name, message.position = command["name"], command["position"]
        message.velocity = command["velocity"]
        self.out.publish(message)

    def hold(self):
        """Stay where we are: target = current angles, speed 0 freezes the sim's setpoint."""
        if self.joints is not None:
            self.send({"name": list(self.joints.name), "position": list(self.joints.position),
                       "velocity": [0.0] * len(self.joints.name)})

    def publish_state(self):
        self.state_pub.publish(String(data=self.machine.state))

    def log_transition(self, t: Transition):
        stamp = self.frame_stamp.sec + self.frame_stamp.nanosec * 1e-9 if self.frame_stamp else None
        latency = round((time.time() - stamp) * 1000, 1) if stamp and t.reason == "occupied" else None
        self.log(event="transition", **{"from": t.old, "to": t.new}, reason=t.reason,
                 frame_stamp=stamp, latency_ms=latency)
        self.get_logger().info(f"{t.old} -> {t.new} ({t.reason})")

    def log(self, **entry):
        with self.log_path.open("a") as handle:
            handle.write(json.dumps({"t": time.time(), **entry}) + "\n")


def main():
    rclpy.init()
    node = SafetyGate()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()
