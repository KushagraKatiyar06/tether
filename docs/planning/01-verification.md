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
- **Result:** **Ubuntu 24.04 + ROS 2 Jazzy.** This WSL2 install is already Ubuntu 24.04.5.
  - Jazzy (May 2024 to May 2029) lists Ubuntu 24.04 amd64 as Tier 1 (best supported).
  - A newer LTS pair exists: Lyrical Luth (May 2026 to May 2031) on Ubuntu 26.04.
  - Both have `ros-base`, `cv-bridge`, `sensor-msgs`, `std-srvs`, `rqt-image-view` and `demo-nodes-py` in the ROS apt index.
  - We keep Jazzy: it is mature, and it matches the installed Ubuntu.
  - docs.ros.org blocked the automated fetch, so the documentation's GitHub source was read instead.
- **Source / date:** REP 2000 (github.com/ros-infrastructure/rep, commit 11ca24a); github.com/ros2/ros2_documentation `source/Releases.rst` (commit 895156e); http://packages.ros.org/ros2/ubuntu/dists/{noble,resolute}. Checked 2026-12-20.

## V2. MuJoCo model of the SO-101 / SO-ARM100

- **Question:** Is there a ready-made MJCF model of the SO-101 or SO-ARM100?
- **Where to check:**
  - github.com/google-deepmind/mujoco_menagerie (look for an `so_arm100` or `so101` folder)
  - github.com/TheRobotStudio/SO-ARM100 (the `Simulation/` folder)
  - github.com/huggingface/lerobot, plus any linked sim repos
- **Expected:** menagerie contains a `trs_so_arm100` model (5 joints + gripper). An SO-101 MJCF may exist in the SO-ARM100 repo.
- **Decision rule:** Use SO-101 if it exists as a working MJCF, because it matches the owner's past hardware. Otherwise use SO-ARM100. Otherwise use any 5–6 joint arm from menagerie and say so in the README.
- **Also record:** the license of the model files (the README must credit them), the joint names, the joint limits from the MJCF, and whether the gripper is a separate actuator.
- **Result:** **SO-101 exists and loads.** Use `mujoco_menagerie/robotstudio_so101` (decision D12).
  - License: Apache-2.0. About 19 MB with meshes. Needs MuJoCo 3.1.3 or later.
  - Loaded and stepped 1000 times in MuJoCo 4.2.0 (CPU, no rendering): joint speeds settled to about 0.
  - 6 joints, 6 position actuators. The gripper is its own joint and actuator, named `gripper`.
  - Timestep in `scene.xml` is 0.005 s. The plan assumes 0.002 s, so `sim.yaml` sets 0.002 (grasp stability still to be tested in M3).
  - Joint limits (rad): shoulder_pan ±1.91986; shoulder_lift ±1.74533; elbow_flex ±1.69; wrist_flex ±1.65806; wrist_roll -2.74385 to 2.84121; gripper -0.17453 to 1.74533.
  - The older `trs_so_arm100` model also loads. TheRobotStudio's own `Simulation/SO101` MJCF exists too; it was not test-loaded.
- **Source / date:** github.com/google-deepmind/mujoco_menagerie (commit c78175e); github.com/TheRobotStudio/SO-ARM100 (commit 141aea7). Checked 2026-12-20.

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
- **Result:** Read from the docs for OpenShell **v0.1.13** (latest release, 2026-12-16). Nothing has been installed or run yet.
  - **Platforms:** Linux Debian/Ubuntu is *Supported*. "Windows (WSL 2 + Docker Desktop)" is *Experimental*. WSL2 with Docker Engine installed inside Ubuntu is **not listed** either way (decision D13).
  - **Docker:** Desktop or Engine 28.0 or later.
  - **Kernel:** Landlock ABI 3+ and seccomp. The WSL kernel 6.18 is built with `CONFIG_SECURITY_LANDLOCK=y` and `CONFIG_SECCOMP_FILTER=y`; OpenShell's own startup probe is the real test (M6).
  - **Install:** `curl -LsSf https://raw.githubusercontent.com/ai-openshell/openshell/main/install.sh | sh`, then `openshell status`. The docs contradict themselves: one paragraph says new releases ship no `.deb`, another says Ubuntu gets one. v0.1.13 has no `.deb` asset, so expect to need `OPENSHELL_INSTALL_METHOD=snap`. The snap needs Docker Engine from apt (not the Docker snap). This WSL has systemd running and `snap` present.
  - **Create:** `openshell sandbox create --name <name> --from <image> --policy <file> --provider <p> -- <command>`. The spec's guess was right.
  - **Own image:** yes, but `--from` no longer builds Dockerfiles. Run `docker build -t tether-agent .` first, then `--from tether-agent`.
  - **Policy YAML:** `version: 1`, `filesystem_policy.read_only/read_write`, `landlock.compatibility` (use `hard_requirement`), `process.run_as_user`, `network_policies.<name>.endpoints[]` + `binaries[]`.
  - **Method and path rules:** yes, with `protocol: rest` and `rules: [{allow: {method, path}}]`. **`enforcement` defaults to `audit` (log but allow), so we must set `enforce`.** Rules apply only to the listed `binaries`.
  - **Logs:** `openshell logs <name> --source sandbox`. A blocked line looks like `NET:OPEN [MED] DENIED /usr/bin/curl(64) -> httpbin.org:443 [policy:- engine:opa] [reason:no matching policy]`. The gateway keeps only the latest 2,000 lines per sandbox, so save the log right after the attack demo.
  - **Secrets:** a custom *provider profile* names the credential and its endpoints. The sandbox sees a placeholder, and the proxy swaps in the real value on the way out. Do not pass secrets with `--env` (the agent could read them).
  - **Host services:** `host.openshell.internal`.
  - **Resources:** no Kubernetes needed (Docker is one of four runtimes). The docs give no RAM figure; measure in M6.
- **Source / date:** github.com/NVIDIA/OpenShell `docs/` (commit cc422a5): about/support-matrix, about/installation, how-it-works/{policies/schema, sandboxes/overview, providers/profiles, inference}, observability/logs; GitHub releases API. Checked 2026-12-20.

## V4. Supported agent runtimes in OpenShell

- **Question:** Which agent runtimes does OpenShell list as supported, and which can call an HTTP or MCP tool?
- **Where to check:** OpenShell docs, under supported agents or the sandbox images.
- **Decision rule (from `05-decisions.md`, D5):**
  1. **Preferred:** our own small Python agent (`agent/`) running in a custom sandbox image. It calls the bridge over HTTP.
  2. **Fallback:** if OpenShell only runs its listed runtimes, pick one that supports an OpenAI-compatible provider *and* MCP (OpenCode is a likely candidate). Point it at UF NaviGator, and connect it to the bridge's MCP wrapper.
- **Result:** **Any agent works; we use our own (D5 preferred path).** OpenShell "runs agents and tools that you install in a user-owned OCI image". The default image is plain Ubuntu 24.04 with no agent in it. No fallback runtime is needed. MCP rules (`protocol: mcp`) also exist for the optional M7 wrapper. To be proven by running it in M6.
- **Source / date:** github.com/NVIDIA/OpenShell `docs/about/support-matrix.mdx` (Agent Workloads) and `docs/about/run-your-first-agent.mdx`. Checked 2026-12-20.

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
- **Result:** From the docs, then tested with a real call on 2026-12-20: `gpt-oss-120b` returned a correct `tool_calls` entry (function `get_weather`, arguments `{"city": "Gainesville, FL"}`) in 0.9 s, 255 tokens. The key can see 16 models, including `gpt-oss-120b`, `gpt-oss-20b`, `llama-3.3-70b-instruct` and `nemotron-3-super-120b-a12b`.
  - **Base URL:** `https://api.navigator.ai.ufl.edu/v1`. The docs moved, and the address the planner expected is the old one.
  - **Policy allow-list host:** `api.navigator.ai.ufl.edu`, port 443.
  - **Who:** any UF student, faculty or staff member can make a personal key, for **locally hosted models only**. Cloud models (Claude, GPT, Gemini) need an approved team.
  - **Tool calling:** "support varies by model". The docs' example uses `gpt-oss-120b` and says it supports function calling. That is our first choice; the others are unconfirmed.
  - **Cost and limits:** $100 per month of local-model credit per personal key, but a new key defaults to a $25 budget per 30 days and expires after 90 days. `gpt-oss-120b` costs $0.06 / $0.15 per million tokens. No numeric rate limit is published, and the API does not expose it to the key (`/key/info` gave 403); it is on the key's page in the portal. Not yet read. A 429 can mean rate limit (retry) or budget used up (do not retry).
  - **Personal portfolio use:** not addressed directly. UF's Acceptable Use Policy permits *incidental personal use* that does not use significant resources, and forbids use for personal commercial purposes or financial gain. The owner confirmed they are allowed to use the key (D14).
- **Source / date:** https://docs.navigator.ai.ufl.edu/docs/toolkit/ (getting-started, access, faq, policies) and /docs/toolkit/capabilities (function calling), /docs/navigator_models/; https://policy.ufl.edu/policy/acceptable-use-policy/. Checked 2026-12-20.

## V6. Headless MuJoCo rendering in WSL2 (added)

- **Question:** Which `MUJOCO_GL` backend works in WSL2 on this PC: `egl` (GPU) or `osmesa` (CPU)?
- **How to check:** in the ROS venv, render a 320×240 frame with each backend and time 100 frames.
- **Expected:** `egl` may or may not work through WSLg's GPU drivers. `osmesa` will work, but slower. 320×240 at 10–15 Hz should be fine on the CPU either way.
- **Result:** **`egl` on the GPU, with two extra settings** (`scripts/env.sh`): `GALLIUM_DRIVER=d3d12` and `MESA_D3D12_DEFAULT_ADAPTER_NAME=NVIDIA`.
  - 320×240, 100 frames: 65 and 67 frames per second on the RTX 2070 Super (two runs).
  - Plain `egl` without those settings rendered on the CPU (`llvmpipe`) at 5 frames per second.
  - `osmesa` (CPU) also works, at 5 frames per second: too slow for the 10–15 Hz target.
  - After the system install, `egl` with the settings measured 61 and 64 frames per second.
- **Source / date:** measured with `scripts/m1_smoke.py`, MuJoCo 4.2.0, 2026-12-20.
