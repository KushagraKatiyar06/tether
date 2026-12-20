#!/usr/bin/env bash
# M4 proof: backend (sim + bridge) in a ROS shell, agent in a ROS-free shell.
#   bash scripts/m4_proof.sh single              one agent run
#   bash scripts/m4_proof.sh batch 10            batch_run.py --n 10
cd "$(dirname "$0")/.."
export TETHER_BRIDGE_TOKEN="$(openssl rand -hex 24)"   # throwaway, never printed
tmp="$(mktemp -d)"
(
  bash scripts/run_all.sh >"$tmp/run_all.out" 2>&1 &
  trap 'kill $(jobs -p) 2>/dev/null; wait' EXIT
  for _ in $(seq 90); do grep -q 'system ready' "$tmp/run_all.out" && break; sleep 0.5; done
  grep -q 'system ready' "$tmp/run_all.out" || { cat "$tmp/run_all.out"; exit 1; }
  # the agent: no ROS in this environment (spec section 4)
  env -u PYTHONPATH -u AMENT_PREFIX_PATH -u VIRTUAL_ENV bash -c '
    case "$0" in
      single) echo "$ python -m tether_agent \"put the cube on the green pad\""
              agent/.venv/bin/python -m tether_agent "put the cube on the green pad" ;;
      batch)  agent/.venv/bin/python scripts/batch_run.py --n "$1" ;;
    esac' "$1" "${2:-10}"
  echo; echo "\$ (sim and bridge warnings)"; grep -hE 'WARN|ERROR|Traceback' logs/arm_sim.log logs/bridge.log logs/vision_monitor.log logs/safety_gate.log || echo none
)
