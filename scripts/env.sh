# Load before running anything:  source scripts/env.sh
# Rendering on the NVIDIA GPU inside WSL2. Without the last two lines, "egl" silently
# renders on the CPU (llvmpipe), which was about 13x slower in the M1 test.
export MUJOCO_GL=egl
export GALLIUM_DRIVER=d3d12
export MESA_D3D12_DEFAULT_ADAPTER_NAME=NVIDIA

export PATH="$HOME/.local/bin:$PATH"   # uv
if [ -f /opt/ros/jazzy/setup.bash ]; then source /opt/ros/jazzy/setup.bash; fi
