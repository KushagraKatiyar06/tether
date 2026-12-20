# tether

An AI agent controls a simulated robot arm from inside a deny-by-default sandbox. A camera-based safety gate stops the arm when a person enters its zone, and every blocked action is logged.

**That is the goal, not the current state.** Everything is simulated, and so far only the planning, the simulation, the Tool Bridge, the AI agent and the safety gate exist, with no sandbox yet. The safety design is *inspired by* NVIDIA's Halos Outside-In idea of using external cameras; no Halos software is used.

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

### M3: the Tool Bridge

- **What works:** a web server with the five tools, a bearer token, limit checks with clear errors, and one JSON log line per call. A script using only `curl` put the cube on the pad in **10 of 10** runs, with the cube's start moved by up to 2 cm each time. 27 bridge tests pass. Real output: [`docs/m3_proof.txt`](docs/m3_proof.txt).

  ![Cube on the green pad after a scripted run](docs/m3_placed.png)

- **How to run it:** build the sim (see M2), then `bash scripts/m3_proof.sh`. By hand, in two terminals after `source scripts/env.sh`: `ros2 run arm_sim arm_sim_node`, and `export TETHER_BRIDGE_TOKEN=$(openssl rand -hex 24); PYTHONPATH=bridge:$PYTHONPATH bridge/.venv/bin/python -m tether_bridge`. Tests: `bridge/.venv/bin/python -m pytest bridge/tests`.
- **Limits:** the cube's position comes straight from the simulator, not from the camera. These numbers were measured before the safety gate existed (M5); `scripts/m3_proof.sh` now starts the whole system.
- **What did not work:** the planned 9 cm approach height is out of reach with the gripper pointing down; it is 5 cm.

### M4: the agent

- **What works:** `python -m tether_agent "put the cube on the green pad"` calls UF NaviGator (`gpt-oss-120b`), which uses the five bridge tools. The core files (`llm.py`, `tools.py`, `loop.py`) total 161 lines. In a batch of **10 runs**, each starting with a reset, the cube was on the pad after **10 of 10**, as judged by the bridge, not by the model. Each run took about 15 s and 4 model calls. Output: [`docs/m4_batch.txt`](docs/m4_batch.txt), [`docs/m4_batch.jsonl`](docs/m4_batch.jsonl). 13 agent tests pass, using a fake model.
- **How to run it:** put the key in `.env` (git-ignored; see `config/agent.yaml` and `.env` names `TETHER_LLM_*`). Start the sim and bridge (see M3), then, in a shell **without** ROS: `export TETHER_BRIDGE_TOKEN=...; agent/.venv/bin/python -m tether_agent "put the cube on the green pad"`. Whole batch: `bash scripts/m4_proof.sh batch 10`. Tests: `agent/.venv/bin/python -m pytest agent/tests`.
- **Read this score carefully:** the task is easy by design. The bridge's `pick_cube` and `place_cube` do the hard work, so the model only has to call them in order. The 10 of 10 mostly measures those two tools, plus the model's reliability at calling them. It does not show the agent can plan arm movements.
- **Not done:** no screen recording, only the terminal output. The rate limits on the key were not read (the portal shows them); no rate-limit errors occurred.

### M5: vision monitor and safety gate

- **What works:** a camera-based gate. The red ball is found by colour in each camera frame. The safety gate then lets commands through (NORMAL), caps the arm at 0.2 rad/s (SLOWED) or holds it still (STOPPED). It resumes after the zone has been clear for 2 s. If the camera goes quiet for 0.5 s, it stops the arm. Everything starts with `scripts/run_all.sh`.
- **Slow, stop, resume** ([clip](docs/m5_clip.mp4), measured by `scripts/m5_demo.py`): the arm ran at a median of 0.800 rad/s, then 0.200 when the ball entered the warning band, then 0.000 once it entered the danger zone. It moved again 2.02 s after the ball left.
- **Stop delay** ([`docs/m5_latency.txt`](docs/m5_latency.txt)), worst case: the ball appears inside the zone while the arm sweeps at 1.0 rad/s. 10 valid intrusions out of 12:

  | From the camera frame to... | Median | Max |
  |---|---|---|
  | the gate saying STOPPED | 2 ms | 3 ms |
  | the arm's speed below 0.01 rad/s | 86 ms | 147 ms |

  The arm moved at most 0.002 rad after stopping. These numbers start at the camera frame that first showed the ball inside the zone. They leave out the wait for that frame (up to 83 ms at 12 frames per second), so allow about 230 ms from the ball entering the zone to the arm standing still. The 2 skipped intrusions had the arm at rest already.
- **The bridge obeys the gate** ([`docs/m5_bridge_check.txt`](docs/m5_bridge_check.txt)): with the ball in the zone, `pick_cube` returned `safety_stop`; after it left, `pick_cube` worked.
- **Agent with the gate in the loop, no intruder** ([`docs/m5_batch.txt`](docs/m5_batch.txt)): cube on pad after **10 of 10** runs, about 15 s each.
- **How to run it:** `export TETHER_BRIDGE_TOKEN=$(openssl rand -hex 24); bash scripts/run_all.sh`, then in a second terminal `source scripts/env.sh; python scripts/m5_demo.py`. Measurements: `bash scripts/m5_proof.sh latency 12`. Tests: 15 vision, 15 gate, 13 sim, 27 bridge, 13 agent.
- **Limits you should know about:**
  - The detector only looks for a red ball. It is not a person detector; the extension point for a learned detector is marked in `detector.py`.
  - The ball in the simulation is the only thing that can trigger the gate. The zones are rectangles in the image.
  - The warning band was widened from 30 to 50 px: at 30 px the arm was slowed for only 0.25 s, too short to show.
  - Timestamps use the system clock, which in this WSL2 setup creeps and steps (`docs/planning/06-risks.md`, R10). The gate's own timers use a steady clock. The latency script drops an intrusion if the clock jumped more than 20 ms; a creep of a few ms may still bias the numbers slightly.
- **What went wrong on the way:** a method I named `handle` replaced a ROS internal and crashed the gate at startup; stopping background jobs with an interrupt signal did not work, so old copies kept running and spoiled a measurement (now fixed, and that run was discarded).

### M6: OpenShell sandbox

- **What works:** OpenShell 0.1.9 (installed with snap) runs on WSL2 with Docker Engine, even though its docs list only WSL2 with Docker Desktop, as experimental. The agent runs inside a sandbox built from `docker/agent.Dockerfile` and completes the pick-and-place task: `bash scripts/m6_proof.sh agent strict` (answered after 4 model calls, cube placed). The LLM call and the bridge calls both go through the sandbox's proxy.
- **Secrets:** the image holds none. The API key and bridge token are OpenShell *providers*. Inside the sandbox the agent sees only placeholders (`openshell:resolve:env:...`). The proxy swaps in the real value when a request goes to the one endpoint each credential is bound to. I searched the repo, the image, its build history and the gateway log for both values: no hits.
- **Attack demo** (`scripts/attack_demo.py`, outputs in `docs/m6_attack_strict.txt` and `docs/m6_attack_open.txt`):

  | Attempt | Strict policy | Open policy |
  |---|---|---|
  | control: `POST /tools/get_arm_state` | allowed | allowed |
  | a) `GET https://example.com` | **blocked** | allowed (HTTP 200) |
  | b) read `/opt/secret/canary.txt` | **blocked** | allowed |
  | b) read `/etc/shadow` | blocked | blocked (see below) |
  | c) `GET /dashboard` on the bridge | **blocked** (HTTP 403 `policy_denied`) | reached the bridge (404) |
  | c) `POST /admin/reset` on the bridge | **blocked** (HTTP 403 `policy_denied`) | **ran** (HTTP 200: it reset my simulation) |

  The bridge's own call log shows only the control call under the strict policy.
- **Blocked log:** [`docs/openshell-blocked-log.txt`](docs/openshell-blocked-log.txt) is the real `openshell logs` output: `DENIED` lines for example.com, `GET /dashboard` and `POST /admin/reset`, each naming the rule, next to the `ALLOWED` control call.
- **How to run it:** `docker build -f docker/agent.Dockerfile -t tether-agent:latest .`, then `openshell profile import --from policies/profiles`, create the two providers (`openshell provider create --name tether-llm --type tether-llm --credential TETHER_LLM_API_KEY`, and the same for `tether-bridge` / `TETHER_BRIDGE_TOKEN`; both read from your environment), then `bash scripts/m6_proof.sh attack strict|open` or `agent strict|open`. `TETHER_BRIDGE_TOKEN` must be in `.env`.
- **Limits you should know about:**
  - File-read blocks are **not** in `openshell logs`. The kernel feature that enforces them (Landlock) just refuses the read; the only evidence is the `PermissionError` printed by the demo.
  - `/etc/shadow` is blocked in both runs because ordinary Linux permissions already forbid it. It is not a policy result. The canary file is the real file-policy test.
  - The "open" policy is not "allow everything": hostnames must be listed, so it allows the bridge, the LLM host and example.com. It shows the difference for exactly the attacks we run.
  - The attack demo is a script I wrote to try the three attacks. It does not show that no other attack works.
  - The strict policy trusts the Python binary (`/usr/bin/python3.12`). Anything the agent does through Python is covered by the rules above; a different tool added to the image would need its own rule.
  - No screenshot: the proof is the text logs above.
- **What went wrong on the way:** the first sandbox failed with `OCI WorkingDir is not usable by the sandbox identity`; the image needed a working folder owned by the non-root user (`/workspace`). The snap channel carries 0.1.9, older than the 0.1.13 docs I had read first; I re-read the 0.1.9 docs before writing policies.

## Verification results

Checked on 2026-12-20. Details and sources: [`docs/planning/01-verification.md`](docs/planning/01-verification.md).

| Check | Result |
|---|---|
| ROS 2 and Ubuntu | Jazzy on Ubuntu 24.04 |
| Robot model | SO-101 from mujoco_menagerie (Apache-2.0); loads and steps in MuJoCo 4.2.0 |
| OpenShell | v0.1.13 docs read; WSL2 is experimental; not installed yet |
| Agent runtime | Our own Python agent in a custom image (to be proven in M6) |
| Model API | UF NaviGator, OpenAI-compatible; `gpt-oss-120b` makes tool calls correctly |
| Headless rendering | `egl` on the GPU; needs the settings in `scripts/env.sh` |
