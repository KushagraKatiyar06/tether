"""rclpy node in a background thread: publishes commands and caches the latest state."""
import threading
import time

import rclpy
from geometry_msgs.msg import PoseStamped
from rclpy.executors import ExternalShutdownException
from sensor_msgs.msg import Image, JointState
from std_msgs.msg import String
from std_srvs.srv import Trigger

from tether_bridge.controller import Snapshot, Unavailable


class RosLink:
    def __init__(self, command_topic, heartbeat_max_s=3.0):
        self.heartbeat_max_s = heartbeat_max_s
        rclpy.init()
        self.node = rclpy.create_node("tether_bridge")
        self.lock = threading.Lock()
        self.joints, self.joints_at, self.cube = None, 0.0, None
        self.safety_raw, self.safety_at = "UNKNOWN", 0.0
        self.publisher = self.node.create_publisher(JointState, command_topic, 10)
        self.node.create_subscription(JointState, "/joint_states", self._on_joints, 10)
        self.node.create_subscription(PoseStamped, "/cube_pose", self._on_cube, 10)
        self.node.create_subscription(String, "/safety_state", self._on_safety, 10)
        self.frame = None
        self.node.create_subscription(Image, "/vision_monitor/debug_image", self._on_frame, 1)
        self.reset_client = self.node.create_client(Trigger, "/sim/reset")
        self.thread = threading.Thread(target=self._spin, daemon=True)
        self.thread.start()

    def _spin(self):
        try:
            rclpy.spin(self.node)
        except ExternalShutdownException:
            pass

    def _on_joints(self, message):
        with self.lock:
            self.joints, self.joints_at = message, time.monotonic()

    def _on_cube(self, message):
        p, q = message.pose.position, message.pose.orientation
        with self.lock:
            self.cube = ((p.x, p.y, p.z), (q.w, q.x, q.y, q.z))

    def _on_frame(self, message):
        self.frame = (message.width, message.height, bytes(message.data)) if message.encoding == "rgb8" else None

    def latest_frame(self):
        """(width, height, rgb bytes) of the newest annotated camera frame, or None."""
        return self.frame

    def _on_safety(self, message):
        self.safety_raw, self.safety_at = message.data, time.monotonic()

    @property
    def safety_state(self):
        """The gate's state, or UNKNOWN if it has gone quiet. Never a stale "NORMAL"."""
        fresh = time.monotonic() - self.safety_at <= self.heartbeat_max_s
        return self.safety_raw if fresh else "UNKNOWN"

    def snapshot(self):
        with self.lock:
            if self.joints is None:
                return None
            names = list(self.joints.name)
            cube = self.cube or (None, None)
            return Snapshot(dict(zip(names, self.joints.position)),
                            dict(zip(names, self.joints.velocity)),
                            time.monotonic() - self.joints_at, cube[0], cube[1],
                            self.safety_state)

    def publish(self, names, positions, speeds):
        message = JointState()
        message.header.stamp = self.node.get_clock().now().to_msg()
        message.name = list(names)
        message.position = [float(p) for p in positions]
        message.velocity = [float(v) for v in speeds]
        self.publisher.publish(message)

    def reset(self, timeout_s=5.0):
        if not self.reset_client.wait_for_service(timeout_sec=timeout_s):
            raise Unavailable("the reset service is not available")
        done = threading.Event()
        future = self.reset_client.call_async(Trigger.Request())
        future.add_done_callback(lambda _: done.set())
        if not done.wait(timeout_s):
            raise Unavailable("the reset service did not answer")
        with self.lock:  # forget state from before the reset
            self.joints, self.cube = None, None
        end = time.monotonic() + timeout_s
        while (self.joints is None or self.cube is None) and time.monotonic() < end:
            time.sleep(0.02)

    def close(self):
        rclpy.try_shutdown()
        self.thread.join(timeout=2)
