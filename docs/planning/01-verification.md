# 01 — Verify before building

Spec section 3 says: *do not assume*. Every item below must be checked against current, official documentation, and the answer recorded here. These results go into the README later.

Rules for whoever fills this in:
- Write the **source URL** and the **date checked** next to every answer.
- If the docs are unclear, say so. Do not guess.
- If a check changes a plan in another doc, update that doc too and add a line to `05-decisions.md`.

The "Expected" lines are what the planner *believes* as of December 2026. Treat them as hypotheses to confirm or correct, not as facts.

---

## V1. ROS 2 distribution vs Ubuntu version

- **Question:** Which Ubuntu version should the WSL2 distro run, and which ROS 2 distro matches it?
- **Where to check:** docs.ros.org, under Releases (look at the "target platforms" for each distro), and REP 2000.
- **Expected:** Ubuntu 24.04 + ROS 2 **Jazzy Jalisco** (LTS, supported until 2029). A newer pairing (Ubuntu 26.04 + the May 2026 ROS 2 release) may also exist.
- **Decision rule:** Prefer the LTS pair with the most mature binary packages, because we need `ros-<distro>-cv-bridge` and the common message packages from apt. Pick the newer pair only if the ROS docs clearly recommend it *and* those packages exist for it.
- **Result:** _TBD_
- **Source / date:** _TBD_

## V2. MuJoCo model of the SO-101 / SO-ARM100

- **Question:** Is there a ready-made MJCF model of the SO-101 or SO-ARM100?
- **Where to check:**
  - github.com/google-deepmind/mujoco_menagerie (look for an `so_arm100` or `so101` folder)
  - github.com/TheRobotStudio/SO-ARM100 (the `Simulation/` folder)
  - github.com/huggingface/lerobot, plus any linked sim repos
- **Expected:** menagerie contains a `trs_so_arm100` model (5 joints + gripper). An SO-101 MJCF may exist in the SO-ARM100 repo.
- **Decision rule:** Use SO-101 if it exists as a working MJCF, because it matches the owner's past hardware. Otherwise use SO-ARM100. Otherwise use any 5–6 joint arm from menagerie and say so in the README.
- **Also record:** the license of the model files (the README must credit them), the joint names, the joint limits from the MJCF, and whether the gripper is a separate actuator.
- **Result:** _TBD_
- **Source / date:** _TBD_

## V3. OpenShell install, CLI and policy schema

- **Question:** What is the exact install command, the sandbox create command, and the policy YAML format?
- **Where to check:** docs.nvidia.com/openshell (quickstart, CLI reference, policy reference) and its GitHub repo.
- **Record exactly:**
  - Install command, and the supported platforms. Is WSL2 + Docker Desktop listed, and is it marked experimental?
  - Minimum Docker version (the spec says 28+).
  - Sandbox create command and flags. The spec guesses `openshell sandbox create --name <name> --policy <file>`; confirm or correct it.
  - How to run *our own* container image or command in a sandbox ("bring your own container" or a custom image).
  - Policy YAML schema: how to allow one host:port, whether HTTP **method and path** rules exist (needed for attack V3-c), and how file system access is restricted.
  - How to view logs (`openshell logs ...`) and what a "blocked" line looks like.
  - How **credentials/providers** work: how the API key reaches the agent without being baked into the image.
  - How a sandbox reaches a service running on the WSL2 host (is it `host.docker.internal`, a gateway IP, or something else?).
  - Resource needs: does OpenShell run a heavy component (for example a Kubernetes-based gateway) that uses a lot of RAM?
- **Result:** _TBD_
- **Source / date:** _TBD_

## V4. Supported agent runtimes in OpenShell

- **Question:** Which agent runtimes does OpenShell list as supported, and which can call an HTTP or MCP tool?
- **Where to check:** OpenShell docs, under supported agents or the sandbox images.
- **Decision rule (from `05-decisions.md`, D5):**
  1. **Preferred:** our own small Python agent (`agent/`) running in a custom sandbox image. It calls the bridge over HTTP.
  2. **Fallback:** if OpenShell only runs its listed runtimes, pick one that supports an OpenAI-compatible provider *and* MCP (OpenCode is a likely candidate). Point it at UF NaviGator, and connect it to the bridge's MCP wrapper.
- **Result:** _TBD_
- **Source / date:** _TBD_

## V5. UF NaviGator API (added; not in the spec)

- **Question:** How exactly do we call NaviGator from code?
- **Where to check:** UF's official NaviGator documentation (log in through UF). Do not paste the API key anywhere in the repo or these docs.
- **Record:**
  - Base URL. *Expected:* an OpenAI-compatible endpoint, possibly `https://api.ai.it.ufl.edu/v1`. **Unconfirmed.**
  - Which models support **tool/function calling** (`tools=` in chat completions). This is critical: the agent depends on it.
  - Rate limits and quotas. The batch run needs at least 10 runs × about 10 calls each.
  - Whether it may be used for personal portfolio projects (check UF's terms).
  - The exact hostname for the OpenShell policy allow list.
- **Quick test (in the agent venv, with the key from an env var):** send one chat completion with one dummy tool, and check that the reply contains a `tool_calls` entry.
- **Result:** _TBD_
- **Source / date:** _TBD_

## V6. Headless MuJoCo rendering in WSL2 (added)

- **Question:** Which `MUJOCO_GL` backend works in WSL2 on this PC: `egl` (GPU) or `osmesa` (CPU)?
- **How to check:** in the ROS venv, render a 320×240 frame with each backend and time 100 frames.
- **Expected:** `egl` may or may not work through WSLg's GPU drivers. `osmesa` will work, but slower. 320×240 at 10–15 Hz should be fine on the CPU either way.
- **Result:** _TBD_ (record the backend and the measured frames per second)
