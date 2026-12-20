# tether

An AI agent controls a simulated robot arm from inside a deny-by-default sandbox. A camera-based safety gate stops the arm when a person enters its zone, and every blocked action is logged.

**That is the goal, not the current state.** Everything is simulated, and so far only the planning, a skeleton, the tools and the simulation node exist. The safety design is *inspired by* NVIDIA's Halos Outside-In idea of using external cameras; no Halos software is used.

## Status

### M0: verification and skeleton

- **What works:** the folder layout, empty packages, dependency files and placeholder config.
- **How to run it:** there is nothing to run yet.
- **What did not work:** docs.ros.org refused automated reading (its GitHub source was used). Nothing has been built with colcon, because ROS 2 is not installed yet.

### M1: environment

- **What works:** ROS 2 Jazzy (`ros2 doctor` passes), Docker Engine 29.10.2 (`hello-world` runs), the three virtual environments, and the SO-101 arm moving in MuJoCo with a frame rendered on the GPU (61 to 67 frames per second at 320×240).

  ![SO-101 arm in a waving pose](docs/m1_render.png)

- **How to set up:** `bash scripts/m1_setup_system.sh`, then restart WSL.
- **How to run the test:** `source scripts/env.sh && ros2_ws/.venv/bin/python scripts/m1_smoke.py`
- **What did not work:** by default the renderer used the CPU and managed only 5 frames per second; `scripts/env.sh` fixes that. The CPU backend `osmesa` is equally slow.

### M2: the simulation as a ROS 2 node

- **What works:** the `arm_sim` node publishes joint angles (50 Hz), the overhead camera (about 12 Hz) and the cube position (10 Hz), follows commands with a speed cap, moves the red intruder ball, and resets. 13 unit tests pass. Real output: [`docs/m2_proof.txt`](docs/m2_proof.txt).

  ![Overhead camera after the arm moved and the intruder entered](docs/m2_camera_moved.png)

- **How to run it:**
  ```bash
  source scripts/env.sh
  cd ros2_ws && python -m colcon build --symlink-install && source install/setup.bash
  ros2 run arm_sim arm_sim_node
  ```
  In a second terminal (after `source scripts/env.sh`): `ros2 run rqt_image_view rqt_image_view /overhead_camera/image`. Tests: `python -m pytest ros2_ws/src/arm_sim/test`.
- **Temporary:** there is no safety gate yet, so commands are published straight to `/arm_cmd_gated` (until M5).
- **What did not work:** the WSL2 clock steps backwards about every half minute, which froze the node's timers for about 0.7 s. The node now uses a steady clock. Message timestamps still use the wall clock (see `docs/planning/06-risks.md`, R10).

## Verification results

Checked on 2026-12-20. Details and sources: [`docs/planning/01-verification.md`](docs/planning/01-verification.md).

| Check | Result |
|---|---|
| ROS 2 and Ubuntu | Jazzy on Ubuntu 24.04 |
| Robot model | SO-101 from mujoco_menagerie (Apache-2.0); loads and steps in MuJoCo 4.2.0 |
| OpenShell | v0.1.13 docs read; WSL2 is experimental; not installed yet |
| Agent runtime | Our own Python agent in a custom image (to be proven in M6) |
| Model API | UF NaviGator, OpenAI-compatible; not called yet |
| Headless rendering | `egl` on the GPU; needs the settings in `scripts/env.sh` |
