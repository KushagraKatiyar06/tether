"""ROS wrapper: camera image in, ZoneStatus and an annotated debug image out."""
import os
from pathlib import Path

import cv2
import rclpy
import yaml
from cv_bridge import CvBridge
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from sensor_msgs.msg import Image
from tether_interfaces.msg import ZoneStatus

from vision_monitor.detector import make_detector, zone_flags

GREEN, AMBER, RED = (0, 200, 0), (255, 170, 0), (255, 0, 0)  # RGB


class VisionMonitor(Node):
    def __init__(self):
        super().__init__("vision_monitor")
        root = Path(os.environ["TETHER_ROOT"])
        self.config = yaml.safe_load((root / "config/zone.yaml").read_text())
        self.detector, self.bridge = make_detector(self.config), CvBridge()
        self.status_pub = self.create_publisher(ZoneStatus, "/zone_occupancy", 10)
        self.debug_pub = self.create_publisher(Image, "/vision_monitor/debug_image", 1)
        self.create_subscription(Image, "/overhead_camera/image", self.on_image, 1)

    def on_image(self, message):
        frame = self.bridge.imgmsg_to_cv2(message, "rgb8")
        detection = self.detector.detect(frame)
        occupied, near = zone_flags(detection, self.config)
        status = ZoneStatus()
        status.header = message.header  # the camera frame's own stamp, for latency
        status.occupied, status.near = occupied, near
        status.intruder_area_px = float(detection.area_px) if detection else 0.0
        self.status_pub.publish(status)
        self.publish_debug(frame, message.header, detection, occupied, near)

    def publish_debug(self, frame, header, detection, occupied, near):
        label, colour = ("OCCUPIED", RED) if occupied else ("NEAR", AMBER) if near else ("CLEAR", GREEN)
        for name, shade in (("warning", AMBER), ("danger", RED)):
            r = self.config[name]
            cv2.rectangle(frame, (r["x"], r["y"]), (r["x"] + r["w"], r["y"] + r["h"]), shade, 1)
        if detection:
            x, y, w, h = detection.bbox
            cv2.rectangle(frame, (x, y), (x + w, y + h), colour, 2)
        cv2.putText(frame, label, (6, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.55, colour, 2)
        out = self.bridge.cv2_to_imgmsg(frame, "rgb8")
        out.header = header
        self.debug_pub.publish(out)


def main():
    rclpy.init()
    node = VisionMonitor()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()
