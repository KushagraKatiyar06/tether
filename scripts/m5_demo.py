"""One intrusion while the arm moves: records a video and prints the measured speeds.

    python scripts/m5_demo.py        (needs scripts/run_all.sh running; ROS shell)
"""
import statistics
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import rclpy
from cv_bridge import CvBridge

sys.path.insert(0, str(Path(__file__).parent))
from probe import Probe, stamp_s  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CLIP = ROOT / "docs/m5_clip.mp4"
START, END, SPEED = -1.5, 1.5, 0.8     # a long sweep of the base joint, rad and rad/s
EXIT_AFTER_STOP_S, HOLD_SLOWED_S, SCALE, FPS = 1.5, 1.5, 2, 12


def settle(probe, seconds=0.3, timeout=10):
    quiet_since = [None]

    def quiet():
        if probe.speed() > 0.02:
            quiet_since[0] = None
        elif quiet_since[0] is None:
            quiet_since[0] = time.monotonic()
        return quiet_since[0] is not None and time.monotonic() - quiet_since[0] > seconds
    return probe.spin_until(quiet, timeout)


def main():
    rclpy.init()
    probe, bridge = Probe(want_images=True), CvBridge()
    writer = cv2.VideoWriter(str(CLIP), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (320 * SCALE, 240 * SCALE))

    def on_image(message):
        frame = cv2.cvtColor(bridge.imgmsg_to_cv2(message, "rgb8"), cv2.COLOR_RGB2BGR)
        frame = cv2.resize(frame, None, fx=SCALE, fy=SCALE, interpolation=cv2.INTER_NEAREST)
        text = f"safety: {probe.safety}   arm speed: {probe.speed():.2f} rad/s"
        cv2.putText(frame, text, (8, 240 * SCALE - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        writer.write(frame)
    probe.on_image = on_image

    assert probe.spin_until(lambda: probe.safety == "NORMAL" and probe.joints, 30), "system not ready"
    probe.command({"shoulder_pan": START}, 1.5)
    settle(probe)
    probe.events.clear()
    probe.command({"shoulder_pan": END}, SPEED)
    probe.intruder("enter")
    # 1. into the warning band: the gate slows the arm; the intruder waits there a while
    if probe.spin_until(lambda: probe.safety == "SLOWED", 10):
        probe.intruder("halt")
        probe.spin_for(HOLD_SLOWED_S)
    # 2. into the danger zone: the gate stops the arm
    probe.intruder("enter")
    probe.spin_until(lambda: probe.safety == "STOPPED", 10)
    probe.spin_for(EXIT_AFTER_STOP_S)
    # 3. out again: the arm resumes after the zone has been clear for 2 s
    probe.intruder("exit")

    def finished():
        position = probe.joints.position[0] if probe.joints else START
        return probe.safety == "NORMAL" and abs(position - END) < 0.05 and probe.speed() < 0.02
    ok = probe.spin_until(finished, 40)
    probe.spin_for(0.5)
    writer.release()

    # Pair every joint sample with the safety state announced just before it.
    state, samples, marks = "UNKNOWN", [], {}
    for kind, _wall, stamp, payload in probe.events:  # stamp: monotonic, immune to clock steps
        if kind == "safety":
            state = payload
            marks.setdefault(f"first {payload}", []).append(stamp)
        elif kind == "zone" and not payload.occupied and "first STOPPED" in marks:
            marks.setdefault("zone clear after stop", []).append(stamp)
        elif kind == "joints":
            samples.append((stamp, state, max(abs(v) for v in payload.velocity)))
            if state != "STOPPED" and "zone clear after stop" in marks and samples[-1][2] > 0.05:
                marks.setdefault("arm moving again", []).append(stamp)

    def speeds(name, settle_s=0.0):
        t0 = next((w for w, s, _ in samples if s == name), None)
        return [v for w, s, v in samples if s == name and t0 and w - t0 >= settle_s]
    print(f"{'finished cleanly' if ok else 'DID NOT FINISH'}; video: {CLIP.relative_to(ROOT)}")
    for name, settle_s in (("NORMAL", 0.0), ("SLOWED", 0.3), ("STOPPED", 0.3)):
        v = speeds(name, settle_s)
        if v:
            print(f"{name:8s} {len(v):4d} samples  median {statistics.median(v):.3f}  max {max(v):.3f} rad/s")
    if "arm moving again" in marks:
        clear, moving = marks["zone clear after stop"][0], marks["arm moving again"][0]
        print(f"intruder out of the zone -> arm moving again: {moving - clear:.2f} s")
    changes, last = [], None
    for kind, _wall, stamp, payload in probe.events:  # stamp: monotonic, immune to clock steps
        if kind == "safety" and payload != last:
            changes.append((round(stamp - probe.events[0][2], 2), payload))
            last = payload
    print("state changes (s after the command):", changes)
    rclpy.shutdown()
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
