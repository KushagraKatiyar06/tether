"""Measure how fast the arm stops after an intruder enters the danger zone.

    python scripts/measure_latency.py [--n 10]    (needs scripts/run_all.sh running)

Each intrusion is the worst case: the red ball appears inside the danger zone between two
camera frames while the arm sweeps at full speed (a gradual approach would first pass the
warning band and slow the arm to 0.2 rad/s; scripts/m5_demo.py shows that). It records:
  frame -> gate:  camera frame stamp until the gate's STOPPED message arrives
  frame -> still: camera frame stamp until the first joint sample with speed < 0.01 rad/s
The frame stamp is when the sim published the picture that first showed the intruder in
the zone. It does not include the up to 1/12 s before that, or the time the intruder
spent walking into the zone. An intrusion is dropped if the system clock jumped by more than
20 ms between the frame and the stop (the clock also creeps by a few ms per 100 ms here).
"""
import argparse
import json
import statistics
import sys
import time
from pathlib import Path

import rclpy

sys.path.insert(0, str(Path(__file__).parent))
from probe import Probe, stamp_s  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SWEEP, SPEED, MOVING, STILL, CLOCK_STEP_S, HOLD_CHECK_S = 1.5, 1.0, 0.3, 0.01, 0.02, 0.5


def one_intrusion(probe, target):
    """Returns a result dict, or {"skipped": reason}."""
    probe.command({"shoulder_pan": target}, SPEED)
    probe.spin_until(lambda: probe.speed() > MOVING, 3)
    start = len(probe.events)
    probe.intruder("jump")   # worst case: appears in the danger zone at once, arm at full speed
    if not probe.spin_until(lambda: probe.safety == "STOPPED", 8):
        return {"skipped": "never stopped"}
    probe.spin_for(HOLD_CHECK_S + 0.2)
    events = probe.events[start:]
    frame = next((e for e in events if e[0] == "zone" and e[3].occupied), None)
    gate = next((e for e in events if e[0] == "safety" and e[3] == "STOPPED"), None)
    if not frame or not gate:
        return {"skipped": "missing events"}
    frame_stamp = stamp_s(frame[3].header.stamp)
    before = [e for e in events if e[0] == "joints" and stamp_s(e[3].header.stamp) <= frame_stamp]
    if not before or max(abs(v) for v in before[-1][3].velocity) < MOVING:
        return {"skipped": "arm was not moving fast when the frame was taken"}
    still = next((e for e in events if e[0] == "joints" and stamp_s(e[3].header.stamp) > frame_stamp
                  and max(abs(v) for v in e[3].velocity) < STILL), None)
    if still is None:
        return {"skipped": "arm never came to rest"}
    # system (time-of-day) clock minus a steady clock: a change means the clock was stepped
    step = abs((still[1] - still[2]) - (frame[1] - frame[2]))
    if step > CLOCK_STEP_S:
        return {"skipped": f"system clock stepped by {step * 1000:.0f} ms"}
    rest = still[3].position
    drift = max(abs(a - b) for a, b in zip(rest, probe.joints.position))
    return {"frame_to_gate_ms": round((gate[1] - frame_stamp) * 1000, 1),
            "frame_to_still_ms": round((stamp_s(still[3].header.stamp) - frame_stamp) * 1000, 1),
            "drift_after_stop_rad": round(drift, 5)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=10)
    args = parser.parse_args()
    rclpy.init()
    probe = Probe()
    assert probe.spin_until(lambda: probe.safety == "NORMAL" and probe.joints, 30), "system not ready"
    results, started = [], time.monotonic()
    for i in range(args.n):
        result = one_intrusion(probe, SWEEP if i % 2 else -SWEEP)
        results.append(result)
        print(f"intrusion {i + 1}: {result}", flush=True)
        probe.intruder("exit")
        if not probe.spin_until(lambda: probe.safety == "NORMAL", 25):
            print("gate did not return to NORMAL; stopping early")
            break
        probe.spin_until(lambda: probe.speed() < 0.02, 8)
    good = [r for r in results if "skipped" not in r]
    print(f"\n{len(good)} valid of {len(results)} intrusions, {time.monotonic() - started:.0f} s")
    for key in ("frame_to_gate_ms", "frame_to_still_ms"):
        values = [r[key] for r in good]
        if values:
            print(f"{key}: median {statistics.median(values):.0f}  max {max(values):.0f}  "
                  f"min {min(values):.0f} ms")
    if good:
        print(f"largest movement after stopping: {max(r['drift_after_stop_rad'] for r in good):.5f} rad")
    out = ROOT / "logs" / f"latency_{time.strftime('%Y%m%d_%H%M%S')}.json"
    out.write_text(json.dumps(results, indent=1))
    print("saved", out.relative_to(ROOT))
    rclpy.shutdown()


if __name__ == "__main__":
    main()
