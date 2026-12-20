#!/usr/bin/env bash
# M5 proof: start the whole system and run one measurement script against it.
#   bash scripts/m5_proof.sh demo            slow, stop and resume with a video
#   bash scripts/m5_proof.sh latency 10      stop delay over 10 intrusions
cd "$(dirname "$0")/.." && source scripts/env.sh
export TETHER_BRIDGE_TOKEN="$(openssl rand -hex 24)"   # throwaway, never printed
tmp="$(mktemp -d)"
bash scripts/run_all.sh >"$tmp/run_all.out" 2>&1 &
trap 'kill $(jobs -p) 2>/dev/null; wait' EXIT
for _ in $(seq 90); do grep -q 'system ready' "$tmp/run_all.out" && break; sleep 0.5; done
grep -q 'system ready' "$tmp/run_all.out" || { cat "$tmp/run_all.out"; exit 1; }
case "$1" in
  demo)    python scripts/m5_demo.py ;;
  latency) python scripts/measure_latency.py --n "${2:-10}" ;;
  bridge)  # what the agent would see while a person is in the zone
    url=http://127.0.0.1:8765; auth="Authorization: Bearer $TETHER_BRIDGE_TOKEN"
    call() { echo "\$ curl -X POST $1"; curl -sS -m 60 -X POST $url$1 -H "$auth" -H 'Content-Type: application/json' -d '{}'; echo; }
    call /tools/get_arm_state
    echo '$ ros2 topic pub --once /sim/intruder std_msgs/msg/String "{data: jump}"'
    ros2 topic pub --once /sim/intruder std_msgs/msg/String "{data: jump}" >/dev/null
    sleep 1; call /tools/get_arm_state
    call /tools/pick_cube
    echo '$ ros2 topic pub --once /sim/intruder std_msgs/msg/String "{data: exit}"'
    ros2 topic pub --once /sim/intruder std_msgs/msg/String "{data: exit}" >/dev/null
    for _ in $(seq 40); do sleep 0.5; curl -s -X POST $url/tools/get_arm_state -H "$auth" -H 'Content-Type: application/json' -d '{}' | grep -q '"safety_state":"NORMAL"' && break; done
    call /tools/get_arm_state
    call /tools/pick_cube
    echo '$ tail -n 6 logs/tool_calls.jsonl'; tail -n 6 logs/tool_calls.jsonl | cut -c1-230
    echo '$ safety events'; tail -n 8 logs/safety_events.jsonl | cut -c1-200 ;;
esac
echo; echo '$ (warnings and errors in the node logs)'
grep -hE 'WARN|ERROR|Traceback' logs/arm_sim.log logs/vision_monitor.log logs/safety_gate.log logs/bridge.log || echo none
