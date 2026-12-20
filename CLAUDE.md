# CLAUDE.md — rules for coding agents on this repo

Project: **tether**, a simulated robot arm controlled by an LLM agent inside an NVIDIA OpenShell sandbox, with a camera-based safety gate. The spec is `Sandboxed_Arm_Agent_Spec.md`. The plan is `docs/planning/` (read `00` through `06` before starting).

## The owner
- New to robotics, ROS 2, MuJoCo and sandboxing. **Explain what you are doing and why in plain language**, and define jargon the first time you use it.
- When there is a real choice of approach, explain the options briefly and **ask** instead of silently picking one. Record the answer in `docs/planning/05-decisions.md`.
- Do not reopen decisions already recorded in `05-decisions.md`.

## Workflow
- Work on **one milestone at a time** (`docs/planning/04-milestones.md`). At the end, show the proof and **stop for the owner's go-ahead**.
- Before writing version-specific commands, check `docs/planning/01-verification.md`. If an item is still _TBD_, verify it from official docs first.
- After each milestone, add a short note to `README.md`: what works, how to run it, and what did not work.

## Honesty (from spec section 9; never break these)
- Never fake output, logs, numbers or screenshots. Report real measured numbers, even when they miss the target.
- If something does not work, say so and document the workaround.
- Never claim NVIDIA Halos, Isaac Sim, or real-hardware results unless they actually happened.

## Code rules
- **Modular:** modules talk only via ROS topics/services or HTTP. No cross-module imports, except `tether_interfaces` messages.
- **Logic core + thin shell:** core logic in pure Python (no `rclpy`, no FastAPI), unit-tested with pytest. ROS and FastAPI files only wire inputs and outputs.
- Settings in `config/*.yaml`. No magic numbers in code.
- Keep files under about 250 lines, and keep the agent (`llm.py` + `tools.py` + `loop.py`) under about 200 lines.
- Secrets (`TETHER_LLM_API_KEY`, `TETHER_BRIDGE_TOKEN`) come only from env vars or the OpenShell provider mechanism. Never commit them. `.env` is git-ignored.

## Environments
- Everything runs inside WSL2 Ubuntu, with the repo at `~/tether`. Do not build from `/mnt/c`.
- Always use the venvs; never install into system Python:
  - `ros2_ws/.venv`: ROS nodes (`--system-site-packages`)
  - `bridge/.venv`: Tool Bridge (`--system-site-packages`)
  - `agent/.venv`: agent (no ROS, on purpose)
- Use uv to manage them (`uv venv`, `uv pip install`). Dependencies are listed in `pyproject.toml` / `requirements.txt`.
- Run `source scripts/env.sh` before ROS commands.

## Hardware budget
i7-9700F (8 threads), RTX 2070 Super 8 GB, 16 GB RAM (WSL capped at about 10 GB). Keep the camera at 320×240, 10–15 Hz. The LLM runs in the cloud (UF NaviGator), so it uses no local VRAM. Close Docker Desktop until M6 if RAM is tight.
