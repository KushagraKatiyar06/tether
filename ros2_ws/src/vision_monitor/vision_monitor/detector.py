"""Find the red intruder in an image and say which zone it touches. No ROS in here."""
from dataclasses import dataclass

import cv2
import numpy as np


@dataclass
class Detection:
    bbox: tuple      # x, y, w, h in pixels
    area_px: float


class ColorDetector:
    """HSV thresholding, a morphological opening to drop specks, then the largest blob."""

    def __init__(self, config):
        self.bands = [(np.array(b["lower"], np.uint8), np.array(b["upper"], np.uint8))
                      for b in config["intruder_hsv"]]
        size = config["morph_kernel_px"]
        self.kernel = np.ones((size, size), np.uint8)
        self.min_area = config["min_area_px"]

    def detect(self, image_rgb):
        hsv = cv2.cvtColor(image_rgb, cv2.COLOR_RGB2HSV)
        mask = np.zeros(hsv.shape[:2], np.uint8)
        for lower, upper in self.bands:
            mask |= cv2.inRange(hsv, lower, upper)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, self.kernel)
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            return None
        biggest = max(contours, key=cv2.contourArea)
        area = cv2.contourArea(biggest)
        return Detection(cv2.boundingRect(biggest), area) if area >= self.min_area else None


def make_detector(config):
    # EXTENSION POINT: replace ColorDetector with a learned detector (e.g. YOLO) here.
    # Anything with detect(image_rgb) -> Detection | None can be plugged in.
    if config["detector"] == "color":
        return ColorDetector(config)
    raise ValueError(f"unknown detector {config['detector']!r}")


def overlaps(bbox, rect):
    x, y, w, h = bbox
    return x < rect["x"] + rect["w"] and x + w > rect["x"] and y < rect["y"] + rect["h"] and y + h > rect["y"]


def zone_flags(detection, config):
    """(occupied, near). near means touching the warning rectangle, which contains the danger one."""
    if detection is None:
        return False, False
    return overlaps(detection.bbox, config["danger"]), overlaps(detection.bbox, config["warning"])
