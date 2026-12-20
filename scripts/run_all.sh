#!/usr/bin/env bash
# Start the whole system: sim, vision monitor, safety gate and Tool Bridge.
#   export TETHER_BRIDGE_TOKEN=$(openssl rand -hex 24)
#   bash scripts/run_all.sh          (Ctrl+C stops everything; logs are in logs/)
cd "$(dirname "$0")/.." && source scripts/env.sh
: "${TETHER_BRIDGE_TOKEN:?set TETHER_BRIDGE_TOKEN first, e.g. export TETHER_BRIDGE_TOKEN=\$(openssl rand -hex 24)}"
mkdir -p logs
bin() { echo "ros2_ws/install/$1/lib/$1/$1_node"; }
"$(bin arm_sim)"        > logs/arm_sim.log 2>&1 &
"$(bin vision_monitor)" > logs/vision_monitor.log 2>&1 &
"$(bin safety_gate)"    > logs/safety_gate.log 2>&1 &
PYTHONPATH="bridge:$PYTHONPATH" bridge/.venv/bin/python -m tether_bridge > logs/bridge.log 2>&1 &
trap 'kill $(jobs -p) 2>/dev/null; wait' EXIT INT TERM

# The gate starts STOPPED and needs 2 s of clear camera frames before it says NORMAL.
for _ in $(seq 60); do
  state="$(timeout 3 ros2 topic echo --once /safety_state --field data 2>/dev/null | head -1)"
  [ "$state" = NORMAL ] && curl -s -o /dev/null 127.0.0.1:8765 && { echo "system ready (safety state NORMAL)"; break; }
  sleep 0.5
done
[ "$state" = NORMAL ] || { echo "not ready after 30 s: see logs/*.log" >&2; exit 1; }
wait
