"""Render real camera frames from the simulator for the vision tests.

    python scripts/make_sample_frames.py            # writes the test frames
    python scripts/make_sample_frames.py --sweep    # prints what the detector sees along the path
"""
import argparse
import os
import sys
from pathlib import Path

os.environ.setdefault("MUJOCO_GL", "egl")
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "ros2_ws/src/arm_sim"), str(ROOT / "ros2_ws/src/vision_monitor")]

import cv2  # noqa: E402
import yaml  # noqa: E402
from arm_sim.sim_core import SimCore  # noqa: E402
from vision_monitor.detector import make_detector, zone_flags  # noqa: E402

NEAR_TRAVEL_M = 0.32  # from --sweep: touches the warning band, not the danger zone
OUT = ROOT / "ros2_ws/src/vision_monitor/test/frames"
POSES = {"arm_reaching": {"shoulder_pan": 0.5, "shoulder_lift": 0.4, "elbow_flex": 0.8},
         "arm_left": {"shoulder_pan": -1.2, "shoulder_lift": -0.3, "elbow_flex": 1.0},
         "arm_over_cube": {"shoulder_pan": 0.45, "shoulder_lift": 1.0, "elbow_flex": 0.2}}


def frame(core, travelled=None, pose=None):
    core.reset(jitter=False)
    if pose:
        core.set_command(list(pose), list(pose.values()), [5.0] * len(pose))
        core.step(2000)
    if travelled is not None:
        core.intruder.travelled = travelled
        core.step(1)
    return core.render()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sweep", action="store_true")
    args = parser.parse_args()
    sim = yaml.safe_load((ROOT / "config/sim.yaml").read_text())
    zone = yaml.safe_load((ROOT / "config/zone.yaml").read_text())
    core = SimCore(ROOT / sim["model_path"], sim)
    detector = make_detector(zone)
    if args.sweep:
        for d in [x * 0.04 for x in range(0, 14)]:
            det = detector.detect(frame(core, d))
            print(f"travelled {d:.2f} m  bbox={det.bbox if det else None}  "
                  f"area={det.area_px if det else 0:.0f}  occupied/near={zone_flags(det, zone)}")
        return
    OUT.mkdir(parents=True, exist_ok=True)
    shots = {"clear_home": frame(core), **{n: frame(core, None, p) for n, p in POSES.items()},
             **{f"{n}_with_intruder_far": frame(core, 0.05, p) for n, p in POSES.items()},
             "intruder_near": frame(core, NEAR_TRAVEL_M),
             "intruder_in": frame(core, core.intruder.total)}
    for name, image in shots.items():
        cv2.imwrite(str(OUT / f"{name}.png"), cv2.cvtColor(image, cv2.COLOR_RGB2BGR))
    print(f"wrote {len(shots)} frames to {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
