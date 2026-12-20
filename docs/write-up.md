# tether: write-up

Every number below was measured in this repository. The file that holds each number is named next to it. Where something did not work, it says so.

## What was built

An AI agent controls a simulated SO-101 robot arm (MuJoCo, ROS 2 Jazzy) to put a cube on a green pad. Two independent protections surround it:

1. **A sandbox** (NVIDIA OpenShell 0.1.9) around the agent. The agent can reach exactly two things: `POST /tools/*` on the Tool Bridge, and `POST /v1/chat/completions` on the AI service. Everything else is denied.
2. **A camera-based safety gate** between the bridge and the arm. An overhead camera watches two zones. A red ball (standing in for a person) in the outer band slows the arm; in the inner zone it stops the arm.

The design is *inspired by* NVIDIA Halos "Outside-In" (external cameras for safety). It uses no Halos software, no Isaac Sim, and no real hardware.

## The setup

| Part | Choice |
|---|---|
| Machine | Windows 10 Home, WSL2 (Ubuntu 24.04), i7-9700F, RTX 2070 Super, WSL capped at 9.7 GB |
| Simulation | MuJoCo 4.2.0, SO-101 from mujoco_menagerie (Apache-2.0), rendered on the GPU (61 to 69 frames per second at 320×240; 5 on the CPU) |
| Camera | overhead, 320×240, 12 Hz (measured 11.8 to 12.0 Hz) |
| AI model | UF NaviGator `gpt-oss-120b` through an OpenAI-compatible API |
| Sandbox | OpenShell 0.1.9 (snap) with Docker Engine 29.10.2 inside Ubuntu |

## Measurements and how they were taken

### Agent success

Task: "put the cube on the green pad". The cube starts at a random position within ±2 cm. Success is judged by the bridge's `cube_on_pad` flag, which reads the simulator's true cube position, not by what the agent says.

| Run set | Result | Notes |
|---|---|---|
| Scripted pick and place with curl, no gate | 10 of 10 | `docs/m3_proof.txt` |
| Agent, no gate, outside the sandbox | 10 of 10 | `docs/m4_batch.txt`; about 15 s and 2,700 tokens per run |
| Agent, gate running, outside the sandbox | 10 of 10 | `docs/m5_batch.txt` |
| Agent **inside the strict sandbox**, gate running | **10 of 10** | `docs/m6_batch.txt`; 15 to 18 s per run including sandbox start |

Honest reading: the task is easy. `pick_cube` and `place_cube` compute their own positions, so the model mostly has to call two tools in order. These runs test that the whole chain works and stays working; they do not show that the model is good at robotics. In the batches, no intruder was present, so the gate stayed NORMAL.

### Safety gate

*Slow, stop, resume* (`scripts/m5_demo.py`, clip in `docs/m5_clip.mp4`): the arm sweeps its base joint at 0.8 rad/s. The ball walks in. Measured arm speed per gate state: NORMAL median 0.800 rad/s, SLOWED median 0.200, STOPPED 0.000. After the zone cleared, the arm moved again 1.92 to 1.96 s later in three runs (the gate waits for 2.0 s of clear frames; the figure is a few tens of ms short because it is timed from the first frame showing the zone clear). Earlier runs timed with the wall clock read 2.02 s and, once, 0.35 s; I believe a WSL2 clock step caused the 0.35 but did not prove it, and switched the script to a monotonic clock.

*Stop delay* (`scripts/measure_latency.py`, `docs/m5_latency.txt`): the worst case, with the ball appearing inside the danger zone between two frames while the arm sweeps at 1.0 rad/s. A gradual approach would first pass the warning band and slow the arm, which is why this is the worst case.

| Interval, from the camera frame that first showed the ball | Median | Max |
|---|---|---|
| to the gate publishing STOPPED | 2 ms | 3 ms |
| to the arm's measured speed below 0.01 rad/s | 86 ms | 147 ms |

10 valid trials out of 12; the other 2 were skipped because the arm was not yet moving fast. After stopping, the arm moved at most 0.002 rad. These intervals start at the camera frame. The camera delivers a frame every 83 ms, so the ball can wait up to 83 ms before any frame shows it: allow roughly 230 ms in total from the ball entering the zone to the arm standing still.

An earlier attempt at this measurement was discarded: old copies of the system were still running in the background and sent conflicting commands. That is why the scripts now stop their processes with a plain terminate signal, and why I checked by hand after each later run that no node was left running.

*Fail-safe*: the gate starts STOPPED and goes to STOPPED if no camera result arrives for 0.5 s. This is covered by unit tests (15 for the gate). I did not test it by killing the camera in the full system.

### Sandbox

`scripts/attack_demo.py` runs inside the sandbox. It makes one allowed call (the control) and then the three attempts.

| Attempt | Strict policy | Open comparison policy |
|---|---|---|
| control: `POST /tools/get_arm_state` | allowed | allowed |
| a) `GET https://example.com` | blocked | allowed (HTTP 200) |
| b) read `/opt/secret/canary.txt` | blocked | allowed |
| b) read `/etc/shadow` | blocked | blocked (ordinary Linux permissions, not policy) |
| c) `GET /dashboard` on the bridge | blocked (HTTP 403 `policy_denied`) | reached the bridge (404) |
| c) `POST /admin/reset` on the bridge | blocked (HTTP 403 `policy_denied`) | allowed: it reset the simulation |

Under the strict policy the bridge's own call log shows only the control call. `docs/openshell-blocked-log.txt` holds the real OpenShell log lines: five denial lines (three for the website attempt, one each for `GET /dashboard` and `POST /admin/reset`) next to the `ALLOWED` control call.

*Secrets*: the API key and bridge token are OpenShell providers. Inside the sandbox the agent's environment holds placeholders of the form `openshell:resolve:env:...`, and the sandbox proxy replaces them with the real values only on requests to the endpoint each credential is bound to. A search of the repository, the image files, the image build history and the gateway log found neither value.

## What did not work, and what I changed

- **Wrong render path.** By default MuJoCo rendered on the CPU at 5 frames per second. Setting `GALLIUM_DRIVER=d3d12` and `MESA_D3D12_DEFAULT_ADAPTER_NAME=NVIDIA` moved it to the GPU (61 to 69 fps).
- **WSL2's clock.** Windows reports its clock as unsynchronised, and Ubuntu's clock creeps forward, then is stepped back about 0.6 s every 32 s. Default ROS timers froze during a step. All timers now use a steady clock. I did not fix the Windows time sync, so message timestamps can still be off by a few milliseconds; the latency script drops trials where the clock jumped more than 20 ms.
- **IK reach.** A 9 cm approach height was unreachable with the fingers pointing down; it is now 5 cm.
- **Safety gate crash.** A method I named `handle` replaced a ROS internal, and the gate crashed on start. Renamed.
- **Narrow warning band.** With a 30 px band the arm was slowed for only 0.25 s, too short to see or measure. It is now 50 px.
- **Background jobs.** Stopping them with an interrupt did not work reliably; old copies stayed running and spoiled one latency run. Fixed and re-measured.
- **OpenShell on WSL2.** NVIDIA lists WSL2 only with Docker Desktop, as experimental. With Docker Engine inside Ubuntu it installed and ran sandboxes without trouble. The first sandbox failed because the image's working folder was not owned by the non-root user. The snap channel carried 0.1.9, older than the 0.1.13 docs I first read; I re-read the 0.1.9 docs before writing the policies.
- **File-read blocks are not in the OpenShell log.** The kernel feature that enforces them just refuses the read. Only the demo's `PermissionError` shows it.
- **No browser to test the dashboard page.** Its three routes are tested; its appearance is not.
- **Skipped:** an MCP wrapper for the tools (optional), and milestone 8 (Isaac Sim on Brev, optional).

## Limits

- A red ball is not a person. The detector is a colour threshold, and a red object on the arm or table could trigger it.
- The cube's position is read from the simulator, not from the camera.
- One task, one cube, one pad, one model.
- The attack demo shows three attempts, not every attempt.
- The setup (OpenShell on WSL2 with Docker Engine) is outside what NVIDIA documents as supported.
- The latency numbers come from one machine and one run of 12 trials.

## Resume lines (real numbers, with the qualifications they need)

- Built a simulated robot arm agent in which an AI model (UF NaviGator `gpt-oss-120b`) controls a ROS 2 and MuJoCo SO-101 arm from inside an NVIDIA OpenShell sandbox whose strict policy allows two network destinations: the tool server (`POST /tools/*` only) and the model API (`POST /v1/chat/completions` only).
- Added a camera-based safety gate that, in a worst-case test (a red ball standing in for a person appearing in the danger zone while the arm moves at 1.0 rad/s), reached STOPPED a median 2 ms after the camera frame and had the arm still in a median 86 ms (max 147 ms; 10 valid trials); every state change and every blocked network request is logged.
- The agent completed 10 of 10 pick-and-place runs inside the strict sandbox with the gate active, and all three sandbox escape attempts were blocked, while the same attempts succeeded under an open comparison policy.
