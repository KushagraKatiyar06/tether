# 02 — Environment setup

Target machine: Windows 10 Home 19045, i7-9700F (8 cores, 8 threads), RTX 2070 Super (8 GB VRAM, driver 596.49), 16 GB RAM.

State on 2026-12-20 (M1): **Ubuntu 24.04 on WSL2, uv, ROS 2 Jazzy, Docker Engine 29.10.2 and the three venvs are installed. `.wslconfig` is applied (9.7 GB RAM, 6 CPUs, 8 GB swap).**

> Commands marked `(PowerShell)` run in Windows. Everything else runs in the Ubuntu terminal.
> Confirm the version-specific commands (Ubuntu version, ROS distro, OpenShell install) against `01-verification.md` before running them.

## Step 1 — Install WSL2 + Ubuntu

```powershell
# (PowerShell, as Administrator)
wsl --install -d Ubuntu-24.04      # use the version chosen in V1
# reboot when asked, then open "Ubuntu" from the Start menu and create a Linux user
wsl -l -v                          # must show VERSION 2
```

Windows 10 needs build 19044 or newer for WSLg (Linux GUI apps). 19045 is fine.

## Step 2 — Limit WSL2 memory (important with 16 GB)

By default, WSL2 can take up to half your RAM, and Docker Desktop runs inside the same WSL2 VM. Without a limit, Windows can start swapping when ROS, MuJoCo, Docker and OpenShell all run together. Create `C:\Users\<you>\.wslconfig`:

```ini
[wsl2]
memory=10GB       # leaves about 6 GB for Windows, VS Code and the browser
processors=6      # leaves 2 cores for Windows
swap=8GB
```

Then run `wsl --shutdown` in PowerShell and reopen Ubuntu. Check with `free -h`.

## Step 3 — GPU check inside WSL2

```bash
nvidia-smi        # must show the RTX 2070 SUPER. Do NOT install a Linux NVIDIA driver inside WSL;
                  # the Windows driver already provides it.
```

We barely need the GPU. MuJoCo physics runs on the CPU, and the camera render is tiny. The GPU matters only if `MUJOCO_GL=egl` works (V6), or for a future YOLO detector.

## Step 4 — Where the code lives (performance)

Ubuntu can read `C:\` through `/mnt/c/...`, but file access across that boundary is **very slow** (colcon builds can take ten times longer). The path `C:\Kushagra Katiyar\...` also contains a space, which breaks some ROS build scripts.

**Plan:** keep the git repo inside the Linux file system, at `~/tether`. Open it from Windows with VS Code's **WSL extension** (`code .` from Ubuntu). Run Claude Code from inside Ubuntu in `~/tether`, too.

```bash
cd ~ && git clone "/mnt/c/Kushagra Katiyar/Projects/tether" tether   # one-time copy, after the first commit
# later: add a GitHub remote and push or pull from ~/tether only
```

(This is decision D8 in `05-decisions.md`.)

## Step 5 — Base tools in Ubuntu

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y git curl build-essential python3-pip python3-venv
curl -LsSf https://astral.sh/uv/install.sh | sh      # installs uv (check the command on docs.astral.sh/uv)
exec $SHELL                                          # reload PATH
uv --version
```

## Step 6 — ROS 2 (native in WSL2, decision D2)

Follow the official "Ubuntu (deb packages)" install page for the distro chosen in V1. The shape is:

```bash
# add the ROS apt repo exactly as the official docs say, then:
sudo apt install -y ros-jazzy-ros-base ros-jazzy-cv-bridge ros-jazzy-sensor-msgs \
                    ros-jazzy-std-srvs ros-jazzy-rqt-image-view python3-colcon-common-extensions
echo "source /opt/ros/jazzy/setup.bash" >> ~/.bashrc
```

Test it: in terminal A, run `ros2 run demo_nodes_py talker`. In terminal B, run `ros2 topic echo /chatter`. (`demo_nodes_py` may need `ros-jazzy-demo-nodes-py`.)

`ros-base` is enough. We do not need the full desktop. `rqt_image_view` is for viewing camera topics.

## Step 7 — Docker Engine inside Ubuntu (version 28 or newer, decision D13)

1. Follow https://docs.docker.com/engine/install/ubuntu/ (Docker's apt repository). Do not use the Docker snap.
2. `sudo usermod -aG docker $USER`, then restart WSL. Members of this group effectively have root inside Ubuntu.
3. Check: `docker version` (both Server and Client must be **28 or newer**) and `docker run --rm hello-world`.

Docker is used **only** for OpenShell (decision D2). ROS does not run in Docker.

## Step 8 — OpenShell (milestone 6, not before)

Install with the exact command from V3. If installing on WSL2 fails, follow `06-risks.md` R1 and **write down what broke**. Never fake the sandbox.

---

## Virtual environment strategy

We have three Python worlds, so we use three environments, one per independent part. Each is created with **uv**.

| Env | Folder | Used by | Python | Sees ROS? |
|---|---|---|---|---|
| ROS env | `ros2_ws/.venv` | `arm_sim`, `vision_monitor`, `safety_gate` | Ubuntu's system Python (3.12 on 24.04) | Yes |
| Bridge env | `bridge/.venv` | FastAPI Tool Bridge (also a ROS node) | Ubuntu's system Python | Yes |
| Agent env | `agent/.venv` | Agent loop, `scripts/attack_demo.py` (when run outside the sandbox) | any Python 3.11+ | **No** |

**Why do the ROS envs "see" system packages?** ROS 2 installs its Python libraries (like `rclpy`) through apt into the system Python, not through pip. A normal venv hides them. Creating the venv with `--system-site-packages` lets it see `rclpy`, while our own packages (MuJoCo, OpenCV, FastAPI) are installed *inside* the venv. Ubuntu 24.04 also blocks `pip install` into system Python (PEP 668), so the venv is required anyway.

**Why does the agent env not see ROS?** The agent must never be able to talk to ROS (spec section 4). Keeping ROS out of its environment makes that true even before the sandbox exists.

### Creating them

```bash
# ROS nodes
cd ~/tether/ros2_ws
uv venv --python /usr/bin/python3 --system-site-packages .venv
source .venv/bin/activate
uv pip install -r requirements.txt          # mujoco, opencv-python-headless, numpy, pyyaml
touch .venv/COLCON_IGNORE                   # stops colcon from scanning the venv

# Bridge
cd ~/tether/bridge
uv venv --python /usr/bin/python3 --system-site-packages .venv
source .venv/bin/activate && uv pip install -e ".[dev]"

# Agent (no ROS)
cd ~/tether/agent
uv venv --python 3.12 .venv
source .venv/bin/activate && uv pip install -e ".[dev]"
```

### Building ROS packages with the venv

There is a known pitfall: colcon-built Python nodes default to the `/usr/bin/python3` shebang, which skips the venv. The fix is to put this in every ROS Python package's `setup.cfg`:

```ini
[build_scripts]
executable = /usr/bin/env python3
```

Then always build and run in this order:

```bash
source /opt/ros/jazzy/setup.bash
source ~/tether/ros2_ws/.venv/bin/activate
cd ~/tether/ros2_ws && python -m colcon build --symlink-install
source install/setup.bash
```

`scripts/env.sh` will wrap these lines so you never have to remember them.

### Rules
- Never `pip install` anything outside a venv. Never use `sudo pip`.
- Each env lists its dependencies in a file in git: `pyproject.toml` for the bridge and agent, `requirements.txt` for `ros2_ws`.
- `.venv/` folders are git-ignored.
- Use `opencv-python-headless`, not `opencv-python`. The non-headless build bundles Qt, which conflicts with ROS.

## Performance budget (rough targets for this PC)

| Component | CPU | RAM | Notes |
|---|---|---|---|
| MuJoCo physics at 500 Hz + JointState at 50 Hz | about 1 core | under 300 MB | |
| Camera render at 320×240, 10–15 Hz | low on `egl`, about 1 core on `osmesa` | small | Keep the resolution low; the danger zone does not need detail |
| Vision monitor (OpenCV HSV threshold) | very low | under 200 MB | |
| Safety gate, bridge | very low | under 300 MB together | |
| Docker Desktop + OpenShell | ? | possibly 2–4 GB | Measure in milestone 6 (V3) |
| Agent | very low | under 200 MB | The LLM runs in the cloud (NaviGator), so it uses no local VRAM |

If RAM gets tight, close Docker Desktop during milestones 1–5. It is not needed until milestone 6.
