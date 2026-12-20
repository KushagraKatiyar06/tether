# 04 — Milestones and tasks

Rules:
- **One milestone at a time.** At the end of each one, show the "Proof" to the owner and **wait for the go-ahead**.
- Every milestone ends with a short README note: what works, how to run it, and what did not work.
- A task is done only when its "Done when" check has actually been run. Paste the real output.

---

## M0 — Verification and skeleton

1. Fill in every item in `01-verification.md` (V1–V6; V3/V4 can be done from docs now and tested in M6).
2. Create the repo skeleton from `03-architecture.md`: empty packages, `pyproject.toml`s, `config/*.yaml` with placeholders, and an updated `.gitignore`.
3. README stub with the two-sentence description and a "Verification results" section.

**Done when:** `01-verification.md` has no _TBD_ except items that can only be tested later, and the owner has reviewed it.

## M1 — Environment

1. WSL2 + Ubuntu, `.wslconfig`, GPU check (`02-environment.md`, steps 1–3).
2. Repo moved to `~/tether` (step 4).
3. uv, ROS 2, `ros2_ws/.venv`, `bridge/.venv`, `agent/.venv`.
4. Docker Desktop 28+ installed and `docker version` checked. (OpenShell itself waits for M6.)
5. Vendor the arm MJCF (from V2) into `arm_sim/models/`, with its license file.
6. `scripts/m1_smoke.py`: load the scene, move each joint through a sine wave, and save a headless render to `docs/m1_render.png` (plus an optional short MP4/GIF).
7. Record the working `MUJOCO_GL` backend and the render FPS (V6).
8. Fill `config/limits.yaml` from the MJCF joint ranges.

**Done when:** `nvidia-smi`, `ros2 doctor`, `docker version` (≥28) and `python scripts/m1_smoke.py` all succeed. The render image shows the arm in a pose other than home.
**Proof:** the render image plus the version output.

## M2 — Sim as a ROS 2 node

1. `tether_interfaces` package with `ZoneStatus.msg`. Build it.
2. `arm_sim/sim_core.py` (pure): step, setpoint ramping by velocity cap, render, reset, intruder motion.
3. `arm_sim/node.py`: the topics and service from the ROS graph table.
4. Unit tests for `sim_core` (ramping respects the velocity cap; reset restores the cube pose).
5. `scripts/env.sh`.

**Done when:**
- `ros2 topic hz /joint_states` ≈ 50 Hz, and `ros2 topic hz /overhead_camera/image` ≈ 10–15 Hz.
- `ros2 topic pub --once /arm_cmd_gated sensor_msgs/msg/JointState "{...}"` moves the arm (visible in `rqt_image_view`).
- `ros2 service call /sim/reset std_srvs/srv/Trigger` works.

**Proof:** a terminal capture of the above, plus a screenshot of the camera topic.

> Until M5, a temporary bridge publishes straight to `/arm_cmd_gated`, or a pass-through remap is used. Write down which in the README note.

## M3 — Tool Bridge

1. `schemas.py` + `validation.py` + their tests (in range, out of range, unknown joint, speed too high).
2. `ros_client.py` (rclpy in a background thread, with state caching).
3. `kinematics.py` (IK) + a test: round-trip FK → IK → FK error < 5 mm on 20 random reachable poses.
4. `skills.py`: `pick_cube`, `place_cube`.
5. `app.py`: the five tools, bearer auth, JSONL logging, the admin reset route.
6. `scripts/scripted_pick_place.sh`: the curl sequence get_state → pick_cube → place_cube → get_state.

**Done when:**
- `pytest bridge/tests` passes.
- Calling without a token → 401. An out-of-range joint → 422 with a clear message, logged as `rejected`.
- The scripted curl pick-and-place puts the cube on the pad (`cube_on_pad: true`) at least 9 times out of 10 with resets in between. If not, fix the skills before adding the LLM.

**Proof:** curl output, a `tool_calls.jsonl` excerpt, and a screenshot or clip.

## M4 — Agent

1. V5 confirmed: the NaviGator base URL, a model with tool calling, rate limits.
2. `llm.py`, `tools.py`, `loop.py`, `main.py` (under ~200 lines together, excluding tests).
3. Unit tests with a fake `ChatProvider`, so no network is needed.
4. `scripts/batch_run.py` (reset → run → check → log).

**Done when:** `python -m tether_agent "put the cube on the green pad"` succeeds, and `batch_run.py --n 10` reports the real success rate. Target ≥ 8/10; if it falls short, improve the prompt or tool descriptions and **report the real number either way**.
**Proof:** a recorded run (terminal + video) and the batch output file.

## M5 — Vision Monitor and Safety Gate

1. `vision_monitor/detector.py` + tests on saved sample frames (intruder in / near / out).
2. `vision_monitor/node.py` + debug image.
3. `safety_gate/state_machine.py` + thorough tests (every transition, clear timer, vision timeout → STOPPED, command filtering in each state).
4. `safety_gate/node.py`. Rewire so the bridge publishes `/arm_cmd` and only the gate publishes `/arm_cmd_gated`.
5. `scripts/measure_latency.py`. Run at least 10 intrusions during motion.
6. `scripts/run_all.sh` now starts everything.

**Done when:** while the arm is moving, the intruder enters the warning band → SLOWED (visibly slower); enters the zone → STOPPED (arm holds, bridge returns `safety_stop`); leaves → resumes after about 2 s. The latency median and max are recorded. Agent success is rerun with the gate in the loop (no intruder) and is still reported.
**Proof:** an annotated video clip (the debug image stream), the `safety_events.jsonl` excerpt, and the latency numbers.

## M6 — OpenShell

1. Install OpenShell (V3). If it fails on WSL2 → `06-risks.md` R1, and document it.
2. Build the agent sandbox image (`docker/agent.Dockerfile`) or use the runtime chosen in V4.
3. Write `policies/agent-strict.yaml`: allow only the bridge host:port (only `POST /tools/*`, if path rules exist) and the NaviGator host.
4. Write `policies/agent-open-for-comparison.yaml`.
5. The API key and bridge token reach the sandbox through the OpenShell provider/credential mechanism, not the image.
6. `scripts/attack_demo.py`: (a) GET a disallowed website, (b) read a file outside the allowed area (for example `/etc/shadow` or the host's repo path), (c) call `GET /dashboard` or `POST /admin/reset` on the bridge.
7. Run the pick-and-place task from inside the strict sandbox. Run `attack_demo.py` in both the strict and open sandboxes.

**Done when:** the agent completes the task inside the strict sandbox. All three attacks are blocked under the strict policy, and the blocks are visible in `openshell logs`. The log is saved to `docs/openshell-blocked-log.txt`. The open policy run shows the difference.
**Proof:** the log file and a screenshot.

## M7 — Polish

1. Dashboard: camera feed with the zone, safety state, last 20 events, last 10 tool calls (served by the bridge, not reachable from the sandbox).
2. Optional MCP wrapper (`mcp_server.py`) over the same tool functions. Mention it in the README only if it works.
3. `docs/architecture.png`, `docs/demo.gif`.
4. README following spec section 9, and `docs/write-up.md` with measured numbers only.
5. Fill in the resume lines (spec section 10) with real numbers.

**Done when:** a fresh reader can follow the README from clone to demo.

## M8 — Optional: Isaac Sim on Brev

Only if time and budget allow. Replay the recorded joint trajectories in Isaac Sim, and record the cost and setup time. Claim it only if it actually ran.
