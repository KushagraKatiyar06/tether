# 03 — Architecture and interfaces

## Design principles

1. **Modules talk only through defined interfaces.** These are ROS topics and services between nodes, and HTTP between the agent and the bridge. No module imports another module's code. The one exception is the tiny shared message package `tether_interfaces`.
2. **Logic core + thin shell.** Each node's real logic (the safety state machine, colour detection, argument validation, IK) is a **plain Python class with no ROS imports**. The ROS node or FastAPI app is a thin wrapper that feeds it inputs and publishes its outputs. This makes the logic unit-testable with `pytest`, without starting ROS.
3. **Config, not constants.** Limits, zones, rates and timeouts live in `config/*.yaml`. Code reads them at startup.
4. **Everything important is logged as JSONL** under `logs/` (git-ignored, except for chosen samples copied into `docs/`).
5. **Small.** If a file passes about 250 lines, split it or simplify it.

## Repository layout

```
tether/
  README.md
  CLAUDE.md                     # rules for the coding agent
  Sandboxed_Arm_Agent_Spec.md
  docs/
    planning/                   # these docs
    architecture.png  demo.gif  openshell-blocked-log.txt  write-up.md   (made in milestone 7)
  config/
    limits.yaml                 # joint limits, speed limits, slowed speed
    zone.yaml                   # danger + warning rectangles, HSV colour range, clear time
    sim.yaml                    # rates, camera resolution, model path, intruder path
  ros2_ws/
    requirements.txt            # pip deps for the ROS venv
    src/
      tether_interfaces/        # ament_cmake: ZoneStatus.msg (the only custom message)
      arm_sim/                  # ament_python: MuJoCo node
        arm_sim/sim_core.py     #   pure: model loading, stepping, setpoint ramping, rendering
        arm_sim/node.py         #   ROS wrapper
        arm_sim/intruder.py     #   pure: scripted intruder path / keypress control
        models/                 #   MJCF arm (vendored, with its license) + scene.xml
        test/
      vision_monitor/
        vision_monitor/detector.py   # pure: Detector interface + ColorDetector  <-- YOLO extension point
        vision_monitor/node.py
        test/
      safety_gate/
        safety_gate/state_machine.py # pure: NORMAL / SLOWED / STOPPED logic
        safety_gate/node.py
        test/
  bridge/
    pyproject.toml
    tether_bridge/
      app.py            # FastAPI routes, auth, logging middleware
      schemas.py        # Pydantic request/response models (validation lives here)
      validation.py     # pure: limit checks against limits.yaml
      kinematics.py     # pure: IK with a read-only MuJoCo model (no physics stepping)
      skills.py         # pure: pick_cube / place_cube as waypoint sequences
      ros_client.py     # rclpy node in a background thread: publishes /arm_cmd, caches state
      mcp_server.py     # (milestone 7) thin MCP wrapper over the same functions
      dashboard/        # (milestone 7) static HTML + MJPEG endpoint
    tests/
  agent/
    pyproject.toml
    tether_agent/
      llm.py            # provider interface + OpenAI-compatible client (NaviGator)
      tools.py          # tool JSON schemas + HTTP calls to the bridge
      loop.py           # the agent loop (with llm.py + tools.py, under ~200 lines)
      main.py           # CLI: python -m tether_agent "put the cube on the green pad"
    tests/
  policies/
    agent-strict.yaml
    agent-open-for-comparison.yaml
  docker/
    agent.Dockerfile    # sandbox image for the agent (if OpenShell allows custom images)
  scripts/
    env.sh              # sources ROS + venv
    run_all.sh          # starts sim, vision, gate, bridge (tmux or background + log files)
    batch_run.py        # runs the agent N times, resets between runs, reports success rate
    measure_latency.py  # computes frame-to-stop delay from logs
    attack_demo.py      # the three escape attempts
  logs/                 # git-ignored
```

## ROS graph

| Topic / service | Type | Publisher | Subscriber(s) | Rate |
|---|---|---|---|---|
| `/joint_states` | `sensor_msgs/JointState` | arm_sim | safety_gate, bridge | 50 Hz |
| `/overhead_camera/image` | `sensor_msgs/Image` (rgb8, 320×240) | arm_sim | vision_monitor | 10–15 Hz |
| `/cube_pose` | `geometry_msgs/PoseStamped` | arm_sim | bridge | 10 Hz |
| `/arm_cmd` | `sensor_msgs/JointState` | bridge | safety_gate | on demand |
| `/arm_cmd_gated` | `sensor_msgs/JointState` | safety_gate | arm_sim | on demand + on state change |
| `/zone_occupancy` | `tether_interfaces/ZoneStatus` | vision_monitor | safety_gate, bridge | per frame |
| `/vision_monitor/debug_image` | `sensor_msgs/Image` | vision_monitor | dashboard, rqt | per frame |
| `/safety_state` | `std_msgs/String` (`NORMAL`, `SLOWED` or `STOPPED`) | safety_gate | bridge | on change, plus 1 Hz heartbeat |
| `/sim/reset` | `std_srvs/Trigger` (service) | arm_sim | bridge (admin only) | on demand |
| `/sim/intruder` | `std_msgs/String` (`enter`, `exit`, `toggle`) | scripts / keyboard | arm_sim | on demand |

### Command message convention (`/arm_cmd`, `/arm_cmd_gated`)

We reuse `sensor_msgs/JointState` instead of a custom message:
- `name`: joint names, including the gripper joint.
- `position`: target angle (rad) per joint. For the gripper: target opening.
- `velocity`: **maximum allowed speed** (rad/s) per joint while moving to the target. It is a cap, not a speed to hold.
- `header.stamp`: when the command was issued.

The sim does not jump to targets. Each physics step, it moves an internal *setpoint* toward the target by at most `velocity × dt`. MuJoCo position actuators then track that setpoint. This is what lets the safety gate slow the arm down by rewriting `velocity`.

### `ZoneStatus.msg` (decision D6)

```
std_msgs/Header header   # stamp = the camera frame's stamp (copied from the Image header)
bool occupied            # intruder inside the danger zone  -> STOPPED
bool near                # intruder inside the warning band -> SLOWED
float32 intruder_area_px # for debugging and thresholds
```

The spec says `/zone_occupancy` is a bool. We need a second level (`near`) for SLOWED, and the camera frame timestamp to **measure frame-to-stop latency**. A plain `std_msgs/Bool` can carry neither.

## Module contracts

### arm_sim
- Loads `scene.xml`: the arm MJCF (from V2), a table, one cube (free body), a green target pad (visual only), an overhead camera, and the intruder (a red sphere, *mocap* body, so we move it by script and physics does not push it).
- Physics at 500 Hz (dt = 2 ms). Publishes joint states at 50 Hz. Renders the camera at the `sim.yaml` rate.
- Real-time pacing: sleeps so that sim time ≈ wall time. Logs a warning if it falls behind.
- Intruder: moves along a scripted path (outside → warning band → danger zone → outside) on a timer, or on `/sim/intruder` messages.
- `/sim/reset`: puts the arm in its home pose, the cube at its start position (optionally randomized ±2 cm, seeded), and the intruder outside.

### vision_monitor
- `Detector` interface: `detect(image_rgb) -> Detection(mask, bbox, area_px)`. `ColorDetector` does HSV thresholding plus morphological opening, then takes the largest contour.
- Zone test: the intruder's bbox overlaps the `danger` rectangle → `occupied`. It overlaps the `warning` rectangle (a bigger rectangle around `danger`) → `near`.
- Publishes the debug image with both rectangles and the bbox drawn, plus a state label.
- **Extension point:** a clearly commented `# EXTENSION POINT: replace ColorDetector with a learned detector (e.g. YOLO)` where the detector is chosen from config.

### safety_gate
- Pure `SafetyStateMachine` with inputs `update_zone(occupied, near, stamp)`, `tick(now)` and `filter_command(cmd)`.
- Transitions:
  - any → `STOPPED` immediately when `occupied`.
  - `NORMAL` → `SLOWED` when `near` and not `occupied`.
  - `STOPPED` → `SLOWED` or `NORMAL` only after the zone has been clear (`occupied == False`) for `clear_time_s` (default 2.0).
  - `SLOWED` → `NORMAL` after `near == False` for `clear_time_s`.
- **Fail-safe:** if no `/zone_occupancy` message arrives within `vision_timeout_s` (for example 0.5 s), go to `STOPPED`. A dead camera must never mean "safe".
- `filter_command`:
  - NORMAL: pass the command through.
  - SLOWED: cap every `velocity` at `slowed_speed`.
  - STOPPED: reject the command (log it), and publish a hold command at the current `/joint_states` positions.
- On every state change: republish the last accepted command with the new speed cap (or a hold), publish `/safety_state`, and append to `logs/safety_events.jsonl`:
  `{"t": ..., "from": "NORMAL", "to": "STOPPED", "reason": "occupied", "frame_stamp": ..., "latency_ms": ...}`

### bridge (FastAPI)
- Binds `0.0.0.0:8765` (from config), so the OpenShell sandbox container can reach it.
- Auth: `Authorization: Bearer <TETHER_BRIDGE_TOKEN>` is required on every `/tools/*` route. The token comes from an env var and is never committed.
- Agent-facing routes (the **only** ones the strict policy allows):

| Method & path | Body | Returns |
|---|---|---|
| `POST /tools/get_arm_state` | `{}` | `{joints: {name: rad}, gripper: "open" or "closed", safety_state, cube_on_pad: bool}` |
| `POST /tools/move_to_pose` | `{"joints": {name: rad}}` **or** `{"xyz": [x, y, z]}`, plus optional `speed` (rad/s) | `{ok, reached: bool, final_joints, safety_state}` or a 422 error |
| `POST /tools/set_gripper` | `{"state": "open" or "closed"}` | `{ok, safety_state}` |
| `POST /tools/pick_cube` | `{}` | `{ok, steps: [...], safety_state}` |
| `POST /tools/place_cube` | `{}` | `{ok, cube_on_pad, safety_state}` |

- Non-agent routes, which the strict policy blocks for the sandbox: `POST /admin/reset`, `GET /dashboard`, `GET /frame.jpg` (a polled JPEG, built in M7 instead of an MJPEG stream), `GET /logs/recent`.
- Validation (Pydantic + `validation.py`): unknown joints, values outside `limits.yaml`, `speed` above `max_speed`, unreachable `xyz` (IK fails) → **422** with a human-readable message, for example `"shoulder_lift=2.9 rad exceeds max 1.92 rad"`. Rejections are logged like any other call.
- If `safety_state == STOPPED`, motion tools return `{ok: false, error: "safety_stop"}` instead of hanging, so the agent can wait and retry.
- Logging: one line per call to `logs/tool_calls.jsonl`:
  `{"t", "tool", "args", "status": "ok" | "rejected" | "error", "result" | "error", "safety_state", "duration_ms"}`
- `skills.py`: `pick_cube` = open → above cube → descend → close → lift. `place_cube` = above pad → descend → open → lift. Uses `/cube_pose` (ground-truth pose from the sim; the README must say so honestly).
- `kinematics.py`: damped least-squares IK using MuJoCo's Jacobian on a *separate, read-only* copy of the same MJCF. No physics stepping, so the bridge never touches the live simulation.

### agent
- `llm.py`: a `ChatProvider` protocol with one method, `complete(messages, tools) -> reply`. The implementation `OpenAICompatibleProvider` reads `TETHER_LLM_BASE_URL`, `TETHER_LLM_MODEL` and `TETHER_LLM_API_KEY` from the environment. The NaviGator base URL (V5) is just configuration; swapping providers needs no code change.
- `tools.py`: JSON schemas for the five tools, and `call_tool(name, args)`, which POSTs to `TETHER_BRIDGE_URL` with the bearer token. These are the agent's only outside contacts.
- `loop.py`: system prompt + user task → model → run the tool calls → feed results back. Stop on a final answer, after `max_steps` (for example 15), or on repeated errors. On `safety_stop`, wait and retry (bounded).
- The agent never imports ROS, never opens files outside its working dir, and never runs a shell.

## Config files (shape)

```yaml
# config/limits.yaml
joints:            # filled from the MJCF in milestone 1 (V2)
  shoulder_pan:  {min: -1.92, max: 1.92}
  # ...
max_speed: 1.5      # rad/s, bridge rejects above this
default_speed: 0.8
slowed_speed: 0.2   # safety gate cap in SLOWED
```

```yaml
# config/zone.yaml   (image pixel coords, 320x240)
danger:  {x: 100, y: 60, w: 120, h: 120}
warning: {x: 70,  y: 30, w: 180, h: 180}
intruder_hsv: {lower: [0, 120, 70], upper: [10, 255, 255]}   # red, check the second hue band too
min_area_px: 30
clear_time_s: 2.0
vision_timeout_s: 0.5
```

## Measurements the design must support

| Acceptance item | How it is measured |
|---|---|
| Success ≥ 8/10 | `batch_run.py` runs: `/admin/reset` → agent task → check `cube_on_pad` → writes `logs/batch_<date>.jsonl` and prints N/M |
| Frame → stopped latency | `safety_events.jsonl`: `t(STOPPED) − frame_stamp`. Also report frame → arm joint speed < 0.01 rad/s from `/joint_states` (`measure_latency.py`). Report median and max over at least 10 intrusions. |
| Joint-limit rejections | Bridge tests, plus a curl example; visible in `tool_calls.jsonl` |
| Sandbox blocks | `attack_demo.py` inside the sandbox; `openshell logs` output saved to `docs/openshell-blocked-log.txt` |
