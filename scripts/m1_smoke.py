"""M1 smoke test: wave every joint, save one rendered frame, time the renderer.

Run from the ros2_ws venv:  python scripts/m1_smoke.py
Pick the render backend with MUJOCO_GL=egl (GPU API) or MUJOCO_GL=osmesa (CPU).
"""
import math
import os
import time
from pathlib import Path

os.environ.setdefault("MUJOCO_GL", "egl")  # must be set before importing mujoco

import cv2
import mujoco
import yaml

ROOT = Path(__file__).resolve().parents[1]


def main():
    cfg = yaml.safe_load((ROOT / "config/sim.yaml").read_text())
    smoke, image = cfg["smoke"], cfg["smoke"]["image"]
    model = mujoco.MjModel.from_xml_path(str(ROOT / smoke["model_path"]))
    model.opt.timestep = cfg["timestep_s"]
    data = mujoco.MjData(model)

    camera = mujoco.MjvCamera()
    for key, value in smoke["camera"].items():
        setattr(camera, key, value)

    # Position actuators: ctrl is the target angle. Each joint gets its own phase.
    low, high = model.actuator_ctrlrange[:, 0], model.actuator_ctrlrange[:, 1]
    middle, amplitude = (low + high) / 2, smoke["amplitude_fraction"] * (high - low) / 2
    seen_min, seen_max = data.qpos.copy(), data.qpos.copy()
    snapshot, snapshot_offset = None, 0.0
    for _ in range(round(smoke["duration_s"] / model.opt.timestep)):
        for i in range(model.nu):
            phase = 2 * math.pi * (data.time / smoke["period_s"] + i / model.nu)
            data.ctrl[i] = middle[i] + amplitude[i] * math.sin(phase)
        mujoco.mj_step(model, data)
        seen_min = [min(a, b) for a, b in zip(seen_min, data.qpos)]
        seen_max = [max(a, b) for a, b in zip(seen_max, data.qpos)]
        offset = abs(data.qpos).sum()  # home is all zeros; keep the pose farthest from it
        if offset > snapshot_offset:
            snapshot, snapshot_offset = data.qpos.copy(), offset

    for i in range(model.njnt):
        print(f"{model.joint(i).name:14s} moved {seen_min[i]:+.2f} to {seen_max[i]:+.2f} rad")

    data.qpos[:] = snapshot
    mujoco.mj_forward(model, data)
    out = ROOT / image["path"]
    out.parent.mkdir(exist_ok=True)
    with mujoco.Renderer(model, image["height"], image["width"]) as renderer:
        renderer.update_scene(data, camera)
        cv2.imwrite(str(out), cv2.cvtColor(renderer.render(), cv2.COLOR_RGB2BGR))
    print(f"saved {out.relative_to(ROOT)} (pose at joint angles {snapshot.round(2).tolist()})")

    size = cfg["camera"]
    with mujoco.Renderer(model, size["height"], size["width"]) as renderer:
        from OpenGL import GL  # asks the live context which device is drawing
        device = GL.glGetString(GL.GL_RENDERER).decode()
        renderer.update_scene(data, camera)
        renderer.render()  # first frame includes one-off setup, so do not time it
        start = time.perf_counter()
        for _ in range(smoke["bench_frames"]):
            renderer.update_scene(data, camera)
            renderer.render()
        fps = smoke["bench_frames"] / (time.perf_counter() - start)
    print(f"backend={os.environ['MUJOCO_GL']} device='{device}' "
          f"{size['width']}x{size['height']} fps={fps:.0f}")


if __name__ == "__main__":
    main()
