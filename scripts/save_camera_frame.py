"""Save the next frame from /overhead_camera/image as a PNG.

    python scripts/save_camera_frame.py out.png
"""
import sys

import cv2
import rclpy
from cv_bridge import CvBridge
from rclpy.wait_for_message import wait_for_message
from sensor_msgs.msg import Image

rclpy.init()
node = rclpy.create_node("save_camera_frame")
ok, message = wait_for_message(Image, node, "/overhead_camera/image", time_to_wait=10.0)
if ok:
    cv2.imwrite(sys.argv[1], CvBridge().imgmsg_to_cv2(message, "bgr8"))
    print(f"saved {sys.argv[1]} ({message.width}x{message.height} {message.encoding})")
node.destroy_node()
rclpy.shutdown()
sys.exit(0 if ok else 1)
