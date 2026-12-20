# 05 — Decisions log

Each entry: what was decided, why, and who decided. The coding agent must not reopen a decision without asking the owner. New decisions go at the bottom.

## D1 — LLM provider: UF NaviGator (cloud), behind a swappable interface
- **Decided by:** owner, 2026-12-20.
- **What:** The agent calls UF NaviGator through an OpenAI-compatible client. The base URL, model and key come from env vars (`TETHER_LLM_*`). Any other OpenAI-compatible provider, including a local Ollama server, can be used by changing config only.
- **Why:** Cloud models call tools more reliably than 7–8B local models that would fit in 8 GB VRAM, and the spec's 8/10 success target needs that. NaviGator is the owner's available provider. It also uses no local GPU or RAM.
- **Open:** confirm the endpoint, a tool-calling model, and the rate limits (V5). The spec's "core must be local and free" is interpreted as *no paid cloud GPU*. Note this in the README.

## D2 — ROS 2 runs natively in WSL2 Ubuntu; Docker only for OpenShell
- **Decided by:** owner, 2026-12-20.
- **Why:** Fewer moving parts while learning ROS. GUI tools work through WSLg. It saves RAM on a 16 GB machine.

## D3 — Tool API: plain HTTP (FastAPI) first, MCP wrapper later
- **Decided by:** owner, 2026-12-20.
- **Why:** HTTP is easy to test with curl and easy to restrict in a sandbox policy. MCP is added in M7 as a thin layer over the same functions, or earlier if V4 forces an MCP-only runtime.

## D4 — Project name "tether"; the spec's folders sit at the repo root
- **Decided by:** owner, 2026-12-20.

## D5 — Agent runtime in the sandbox: our own Python agent first
- **Decided by:** planner (Opus), pending V4.
- **What:** Run `agent/` in a custom sandbox image. If OpenShell does not allow that, use a listed runtime that supports OpenAI-compatible providers and MCP, and connect it through the MCP wrapper.
- **Why:** It keeps the agent under 200 lines and fully understood, which makes it easier to explain in an interview.

## D6 — `/zone_occupancy` uses a small custom message instead of a bare bool
- **Decided by:** planner (Opus). The owner may override.
- **What:** `tether_interfaces/ZoneStatus` = header + `occupied` + `near` + `intruder_area_px`.
- **Why:** SLOWED needs a "near" level, and the latency measurement needs the camera frame's timestamp. Neither fits in `std_msgs/Bool`. It is the only custom message; everything else uses standard types.

## D7 — Three virtual environments, managed by uv
- **Decided by:** planner (Opus), following the owner's "use virtual environments" requirement.
- **What:** `ros2_ws/.venv` and `bridge/.venv` (with `--system-site-packages`, so they can see `rclpy`), and `agent/.venv` (fully isolated, no ROS). See `02-environment.md`.

## D8 — Working copy lives in the WSL2 file system (`~/tether`)
- **Decided by:** planner (Opus). **Owner to confirm.**
- **Why:** `/mnt/c` is slow for builds, and the Windows path contains a space, which breaks some ROS tooling. Edit with VS Code's WSL extension, and run Claude Code inside Ubuntu.

## D9 — Logic core + thin ROS/HTTP shell, tested with pytest
- **Decided by:** planner (Opus).
- **Why:** The safety logic is the most important code in the project, and it must be testable without starting ROS or the simulator.

## D10 — Safety gate fails safe on missing vision data
- **Decided by:** planner (Opus).
- **What:** If no `/zone_occupancy` message arrives within `vision_timeout_s`, the gate goes to STOPPED.
- **Why:** A safety system that treats "no data" as "all clear" is not a safety system. This is also a good point for the write-up.

## D11 — Cube pose comes from the simulator (ground truth) in v1
- **Decided by:** planner (Opus).
- **Why:** Scope. Perception for grasping is not what this project demonstrates. The README must say this honestly.

## D12 — Arm model: SO-101 from mujoco_menagerie
- **Decided by:** the V2 decision rule, 2026-12-20.
- **What:** `robotstudio_so101` (Apache-2.0). It loads in MuJoCo and matches the owner's past hardware.

## D13 — How to get Docker on Windows 10 Home
- **Decided by:** owner, 2026-12-20.
- **What:** Docker Engine (from Docker's apt repository) inside the WSL2 Ubuntu. No Docker Desktop.
- **Why:** Docker Desktop does not list Windows Home. This also saves RAM.
- **Risk:** OpenShell lists WSL2 only with Docker Desktop (experimental). If it fails in M6, see `06-risks.md` R1.

## D14 — Using a UF NaviGator key for a personal portfolio project
- **Decided by:** owner, 2026-12-20: they are allowed to use their UF NaviGator key for this project.
- **What:** NaviGator, model `gpt-oss-120b`. The key lives only in the git-ignored `.env` (the owner pasted it in chat once, so it is also in this session's transcript).

## D15 — Bridge behaviour before the safety gate exists
- **Decided by:** the coding agent in M3, following the plan's M2 note. The owner may override.
- **What:** `config/bridge.yaml` sends commands to `/arm_cmd_gated` (becomes `/arm_cmd` in M5). `safety_state` reads `UNKNOWN` because nothing publishes it yet.
- **Also:** `/sim/reset` now moves the cube by up to 2 cm (seeded), so repeated runs are not identical. `/admin/reset` needs the token too.

## D16 — Warning band 50 px wide, and two extra intruder commands
- **Decided by:** the coding agent in M5. The owner may override.
- **What:** the warning rectangle is 50 px (12.5 cm) wider than the danger rectangle on each side. The intruder accepts `halt` (wait in place) and `jump` (appear at the deepest point at once).
- **Why:** with 30 px the arm was slowed for only 0.25 s. `halt` lets the demo hold the ball in the band. `jump` gives the worst case for the stop delay, because the arm is at full speed when the ball arrives.

## D17 — OpenShell setup choices (M6)
- **Decided by:** the coding agent in M6. The owner may override.
- **What:** (1) install with the snap (the only Linux route for this release), version 0.1.9; (2) secrets are *endpointless* provider profiles (`policies/profiles/`) bound to endpoints by `credential_binding` in the policy, so all network rules sit in one readable policy file; (3) the open policy lists example.com explicitly because wildcards need three name parts; (4) a canary file `/opt/secret/canary.txt` is baked into the image as the file-policy attack target; (5) the bridge token is generated once and kept in `.env` so the sandbox provider and the bridge agree.
- **Why:** each choice keeps the demo honest and the secrets out of the image and the policy files.
