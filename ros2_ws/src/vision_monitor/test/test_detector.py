from pathlib import Path

import cv2
import numpy as np
import pytest
import yaml

from vision_monitor.detector import ColorDetector, make_detector, overlaps, zone_flags

ROOT = Path(__file__).resolve().parents[4]
FRAMES = Path(__file__).parent / "frames"
CONFIG = yaml.safe_load((ROOT / "config/zone.yaml").read_text())


def load(name):
    return cv2.cvtColor(cv2.imread(str(FRAMES / f"{name}.png")), cv2.COLOR_BGR2RGB)


def flags(name):
    return zone_flags(make_detector(CONFIG).detect(load(name)), CONFIG)


def test_empty_scene_is_clear():
    assert flags("clear_home") == (False, False)


@pytest.mark.parametrize("name", ["arm_reaching", "arm_left", "arm_over_cube"])
def test_the_arm_alone_is_never_an_intruder(name):
    assert flags(name) == (False, False)


@pytest.mark.parametrize("name", ["arm_reaching", "arm_left", "arm_over_cube"])
def test_intruder_outside_the_view_with_the_arm_moved_is_clear(name):
    assert flags(f"{name}_with_intruder_far") == (False, False)


def test_intruder_in_the_warning_band_is_near_not_occupied():
    assert flags("intruder_near") == (False, True)


def test_intruder_in_the_danger_zone_is_occupied():
    assert flags("intruder_in") == (True, True)


def test_detection_box_is_around_the_red_ball():
    box = make_detector(CONFIG).detect(load("intruder_near")).bbox
    assert 30 < box[2] < 45 and 30 < box[3] < 45


def test_both_red_hue_bands_are_detected():
    detector = make_detector(CONFIG)
    for hue in (2, 176):  # either side of the wrap-around at 0/180
        hsv = np.full((240, 320, 3), (60, 0, 80), np.uint8)
        hsv[100:140, 100:140] = (hue, 220, 220)
        assert detector.detect(cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB)) is not None, hue


def test_green_blue_and_yellow_are_not_red():
    detector = make_detector(CONFIG)
    for hue in (25, 60, 110):
        hsv = np.full((240, 320, 3), (hue, 220, 220), np.uint8)
        assert detector.detect(cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB)) is None, hue


def test_specks_below_min_area_are_ignored():
    image = np.zeros((240, 320, 3), np.uint8)
    image[100:104, 100:104] = (255, 0, 0)
    assert ColorDetector(CONFIG).detect(image) is None


def test_overlap_rules():
    rect = {"x": 10, "y": 10, "w": 10, "h": 10}
    assert overlaps((5, 5, 6, 6), rect) and not overlaps((0, 0, 10, 10), rect)
    assert not overlaps((20, 10, 5, 5), rect) and overlaps((19, 19, 5, 5), rect)


def test_unknown_detector_name_is_an_error():
    with pytest.raises(ValueError):
        make_detector({**CONFIG, "detector": "yolo"})
