# 06 — Risks and fallbacks

Ordered by how likely they are to cost time.

## R1 — OpenShell does not work on WSL2 + Docker Desktop (experimental)
- **Signs:** the install fails, the sandbox will not start, networking is broken, or logs are missing.
- **First try:** check the OpenShell GitHub issues for WSL2, check the Docker version (28+), and restart Docker Desktop and `wsl --shutdown`.
- **Fallback:** an Ubuntu VM (Hyper-V is not on Windows 10 Home, so use VirtualBox or VMware Player, or dual-boot Ubuntu). Run only the agent sandbox there, pointed at the bridge on the Windows/WSL host over the LAN.
- **Must do:** write down exactly what broke, with error messages, in the README. Never fake sandbox output (spec section 2).
- **Outcome (M6):** did not happen. OpenShell 0.1.9 (snap) installed and ran sandboxes on WSL2 with Docker Engine inside Ubuntu (no Docker Desktop), kernel 6.18.58.1-microsoft-standard-WSL2. No fallback VM needed. It is still unsupported by NVIDIA for this setup, so a future release may behave differently.

## R2 — RAM pressure (16 GB)
- **Signs:** Windows becomes sluggish, WSL gets killed, or the sim falls behind real time.
- **Mitigations:** the `.wslconfig` limit, Docker Desktop closed until M6, `ros-base` instead of desktop, a 320×240 camera, a cloud LLM. Measure OpenShell's footprint in M6.

## R3 — The sandbox cannot reach the bridge on the WSL2 host
- **Signs:** connection refused or a timeout from inside the sandbox, even with the allow rule present.
- **Mitigations:** the bridge binds `0.0.0.0`. Try `host.docker.internal`, then the WSL2 eth0 IP. Check V3 for OpenShell's documented way. Keep the bridge host configurable through `TETHER_BRIDGE_URL`.

## R4 — NaviGator: no tool-calling model, strict rate limits, or terms of use
- **Mitigations:** the provider is swappable (D1). Use a different OpenAI-compatible endpoint, or a local Ollama model as a documented fallback, and report its success rate honestly. Add retry with backoff in `llm.py`. Space out batch runs.

## R5 — Headless rendering fails in WSL2 (`egl`)
- **Mitigation:** `MUJOCO_GL=osmesa` (`sudo apt install libosmesa6`). It is CPU-based but fine at 320×240 and 10 Hz.

## R6 — The grasp is unreliable in MuJoCo (cube slips, IK misses)
- **Signs:** the scripted pick-and-place in M3 is below 9/10.
- **Mitigations:** tune the cube friction and mass, the gripper actuator gain, and the approach height. Add a short settle delay before closing. Fix this in M3, *before* adding the LLM, so agent failures are not confused with grasp failures.

## R7 — ROS Python nodes do not see venv packages
- **Signs:** `ModuleNotFoundError: mujoco` when running `ros2 run`.
- **Fix:** the `setup.cfg` `[build_scripts]` executable trick plus building with `python -m colcon` from the activated venv (`02-environment.md`).

## R8 — Red-colour detection is fooled by the scene
- **Mitigation:** keep everything else in the scene non-red (the arm, cube and pad avoid red; the pad is green). Red needs two HSV hue ranges (0–10 and 170–180). Test on saved frames.

## R9 — Scope creep
- **Mitigation:** the dashboard, MCP and Isaac Sim are all M7/M8. Do not start them before M6 is done.

## R10 — The WSL2 wall clock steps backwards (seen in M2)
- **Seen:** the system (time-of-day) clock jumped back 0.66 s while the monotonic clocks did not. ROS timers on the default clock paused for that long. In later runs it repeated about every 31.5 s (steps of 0.64 to 0.70 s).  `ros2 topic hz` can read about 9% high when a step falls inside its window.
- **Cause (M3):** Windows reports its clock as not synchronized, about 0.49 s ahead of `ntp.ubuntu.com`. Ubuntu's clock creeps forward about 2% and `systemd-timesyncd` steps it back about 0.6 s at each 32 s poll. That Windows is what pushes it forward is inferred, not proven.
- **Fix to try (on Windows):** sync the Windows clock and keep its time service on.
- **Done:** `arm_sim` timers use the steady clock. Every later node must do the same, including the gate's vision timeout and clear timer.
- **M5:** the gate's timers are steady. Message stamps still use the wall clock. `scripts/measure_latency.py` drops an intrusion if the clock jumped by more than 20 ms between the frame and the stop. The Windows clock fix has not been applied (during M5 it was about 1.3 s off).
