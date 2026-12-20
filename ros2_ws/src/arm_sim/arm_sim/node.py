"""ROS 2 wrapper around SimCore: it only moves data between topics and the core."""
import os
import time
from pathlib import Path

import rclpy
import yaml
from cv_bridge import CvBridge
from geometry_msgs.msg import PoseStamped
from rclpy.clock import Clock, ClockType
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from sensor_msgs.msg import Image, JointState
from std_msgs.msg import String
from std_srvs.srv import Trigger

from arm_sim.sim_core import SimCore


class ArmSimNode(Node):
    def __init__(self):
        super().__init__("arm_sim")
        root = Path(os.environ["TETHER_ROOT"])  # set by scripts/env.sh
        config = yaml.safe_load((root / "config/sim.yaml").read_text())
        limits = yaml.safe_load((root / "config/limits.yaml").read_text())
        self.default_speed = limits["default_speed"]
        self.max_lag = config["max_lag_s"]
        self.core = SimCore(root / config["model_path"], config)
        self.bridge = CvBridge()

        self.joint_pub = self.create_publisher(JointState, "/joint_states", 10)
        self.image_pub = self.create_publisher(Image, "/overhead_camera/image", 1)
        self.cube_pub = self.create_publisher(PoseStamped, "/cube_pose", 10)
        self.create_subscription(JointState, "/arm_cmd_gated", self.on_command, 10)
        self.create_subscription(String, "/sim/intruder", self.on_intruder, 10)
        self.create_service(Trigger, "/sim/reset", self.on_reset)

        self.core.render()  # the first frame sets up OpenGL; do it before the clock starts
        self.clock_start = time.monotonic()
        self.sim_elapsed = 0.0
        # Timers must not follow the time of day: in WSL2 it can step backwards, which
        # froze every timer for that long (06-risks.md R10). The steady clock never jumps.
        self.steady = Clock(clock_type=ClockType.STEADY_TIME)
        self.every(1.0 / config["physics_timer_hz"], self.on_physics)
        self.every(1.0 / config["joint_state_hz"], self.publish_joints)
        self.every(1.0 / config["cube_pose_hz"], self.publish_cube)
        self.every(1.0 / config["camera"]["hz"], self.publish_image)
        if config["intruder_period_s"] > 0:
            self.every(config["intruder_period_s"],
                       lambda: self.core.intruder.command("toggle"))
        self.get_logger().info(f"sim running, joints: {', '.join(self.core.joint_names)}")

    def every(self, period_s, callback):
        self.create_timer(period_s, callback, clock=self.steady)

    def on_physics(self):
        """Step until simulated time has caught up with wall-clock time."""
        behind = time.monotonic() - self.clock_start - self.sim_elapsed
        if behind > self.max_lag:
            self.get_logger().warning(f"sim fell {behind:.2f} s behind real time",
                                      throttle_duration_sec=2.0)
            self.sim_elapsed += behind - self.max_lag  # drop the backlog, do not fast-forward
            behind = self.max_lag
        steps = int(behind / self.core.dt)
        self.core.step(steps)
        self.sim_elapsed += steps * self.core.dt

    def stamped(self, message, frame):
        message.header.stamp = self.get_clock().now().to_msg()
        message.header.frame_id = frame
        return message

    def publish_joints(self):
        position, velocity = self.core.joint_state()
        message = self.stamped(JointState(), "base")
        message.name = self.core.joint_names
        message.position = position.tolist()
        message.velocity = velocity.tolist()
        self.joint_pub.publish(message)

    def publish_cube(self):
        position, (w, x, y, z) = self.core.cube_pose()
        message = self.stamped(PoseStamped(), "base")
        p, q = message.pose.position, message.pose.orientation
        p.x, p.y, p.z = position.tolist()
        q.w, q.x, q.y, q.z = float(w), float(x), float(y), float(z)
        self.cube_pub.publish(message)

    def publish_image(self):
        image = self.bridge.cv2_to_imgmsg(self.core.render(), encoding="rgb8")
        self.image_pub.publish(self.stamped(image, "overhead_camera"))

    def on_command(self, message):
        try:
            self.core.set_command(list(message.name), list(message.position),
                                  list(message.velocity), self.default_speed)
        except ValueError as error:
            self.get_logger().warning(f"command rejected: {error}")

    def on_intruder(self, message):
        try:
            self.core.intruder.command(message.data)
        except ValueError as error:
            self.get_logger().warning(str(error))

    def on_reset(self, _request, response):
        self.core.reset()
        x, y, _ = self.core.cube_pose()[0]
        self.get_logger().info(f"reset: cube at x={x:.3f} y={y:.3f}")
        response.success, response.message = True, "simulation reset"
        return response


def main():
    rclpy.init()
    node = ArmSimNode()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.core.close()
        node.destroy_node()
        rclpy.try_shutdown()
