# Load before running anything:  source scripts/env.sh
# Rendering on the NVIDIA GPU inside WSL2. Without the last two lines, "egl" silently
# renders on the CPU (llvmpipe), which was about 13x slower in the M1 test.
export MUJOCO_GL=egl
export GALLIUM_DRIVER=d3d12
export MESA_D3D12_DEFAULT_ADAPTER_NAME=NVIDIA

export PATH="$HOME/.local/bin:$PATH"   # uv
export TETHER_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source /opt/ros/jazzy/setup.bash
source "$TETHER_ROOT/ros2_ws/.venv/bin/activate"
if [ -f "$TETHER_ROOT/ros2_ws/install/setup.bash" ]; then source "$TETHER_ROOT/ros2_ws/install/setup.bash"; fi
