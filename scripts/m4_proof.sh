#!/usr/bin/env bash
# M4 proof: backend (sim + bridge) in a ROS shell, agent in a ROS-free shell.
#   bash scripts/m4_proof.sh single              one agent run
#   bash scripts/m4_proof.sh batch 10            batch_run.py --n 10
cd "$(dirname "$0")/.."
export TETHER_BRIDGE_TOKEN="$(openssl rand -hex 24)"   # throwaway, never printed
tmp="$(mktemp -d)"
(
  source scripts/env.sh
  ros2_ws/install/arm_sim/lib/arm_sim/arm_sim_node >"$tmp/sim.log" 2>&1 &
  PYTHONPATH="bridge:$PYTHONPATH" bridge/.venv/bin/python -m tether_bridge >"$tmp/bridge.log" 2>&1 &
  trap 'kill -INT $(jobs -p) 2>/dev/null; wait' EXIT
  for _ in $(seq 50); do curl -s -o /dev/null 127.0.0.1:8765 && break; sleep 0.2; done
  sleep 2
  # the agent: no ROS in this environment (spec section 4)
  env -u PYTHONPATH -u AMENT_PREFIX_PATH -u VIRTUAL_ENV bash -c '
    case "$0" in
      single) echo "$ python -m tether_agent \"put the cube on the green pad\""
              agent/.venv/bin/python -m tether_agent "put the cube on the green pad" ;;
      batch)  agent/.venv/bin/python scripts/batch_run.py --n "$1" ;;
    esac' "$1" "${2:-10}"
  echo; echo "\$ (sim and bridge warnings)"; grep -hE 'WARN|ERROR|Traceback' "$tmp/sim.log" "$tmp/bridge.log" || echo none
)
