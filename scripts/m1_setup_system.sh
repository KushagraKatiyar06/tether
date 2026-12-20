#!/usr/bin/env bash
# M1 system packages (needs sudo): ROS 2 Jazzy, Docker Engine, render libraries.
# Sources: docs.ros.org "Ubuntu (deb packages)" and docs.docker.com/engine/install/ubuntu.
# Run as your normal user:  bash scripts/m1_setup_system.sh
set -euo pipefail
[ "$(id -u)" -ne 0 ] || { echo "Run without sudo; the script calls sudo itself."; exit 1; }
. /etc/os-release
tmp="$(mktemp -d)"

sudo apt update && sudo apt upgrade -y
sudo apt install -y git curl ca-certificates build-essential python3-venv python3-pip \
  software-properties-common locales libegl1 libgl1 libosmesa6 mesa-utils

# --- ROS 2 Jazzy ---
sudo locale-gen en_US en_US.UTF-8
sudo add-apt-repository -y universe
ver=$(curl -fsSL -o /dev/null -w '%{url_effective}' \
  https://github.com/ros-infrastructure/ros-apt-source/releases/latest | awk -F/ '{print $NF}')
curl -fsSL -o "$tmp/ros2-apt-source.deb" \
  "https://github.com/ros-infrastructure/ros-apt-source/releases/download/${ver}/ros2-apt-source_${ver}.${VERSION_CODENAME}_all.deb"
sudo dpkg -i "$tmp/ros2-apt-source.deb"
sudo apt update
sudo apt install -y ros-jazzy-ros-base ros-jazzy-cv-bridge ros-jazzy-sensor-msgs \
  ros-jazzy-std-srvs ros-jazzy-rqt-image-view ros-jazzy-demo-nodes-py \
  python3-colcon-common-extensions

# --- Docker Engine (decision D13) ---
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
sudo tee /etc/apt/sources.list.d/docker.sources >/dev/null <<EOS
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: ${VERSION_CODENAME}
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOS
sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
# Lets you run docker without sudo. Members of this group effectively have root in Ubuntu.
sudo usermod -aG docker "$USER"

echo "Done. Now run 'wsl --shutdown' in PowerShell and reopen Ubuntu."
