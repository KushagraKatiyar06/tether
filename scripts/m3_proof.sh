#!/usr/bin/env bash
# M3 proof: start sim and bridge, show 401 and 422, then scripted pick and place.
#   bash scripts/m3_proof.sh [runs] 2>&1 | tee docs/m3_proof.txt
cd "$(dirname "$0")/.." && source scripts/env.sh
export TETHER_BRIDGE_TOKEN="$(openssl rand -hex 24)"   # throwaway, never printed
tmp="$(mktemp -d)"
ros2_ws/install/arm_sim/lib/arm_sim/arm_sim_node >"$tmp/sim.log" 2>&1 &
sim_pid=$!
PYTHONPATH="bridge:$PYTHONPATH" bridge/.venv/bin/python -m tether_bridge >"$tmp/bridge.log" 2>&1 &
bridge_pid=$!
trap 'kill -INT $bridge_pid $sim_pid 2>/dev/null; wait $bridge_pid $sim_pid 2>/dev/null' EXIT
for _ in $(seq 50); do curl -s -o /dev/null 127.0.0.1:8765 && break; sleep 0.2; done
sleep 2
url=http://127.0.0.1:8765
auth="Authorization: Bearer $TETHER_BRIDGE_TOKEN"
json='Content-Type: application/json'

echo '$ curl -X POST /tools/get_arm_state      (no token)'
curl -sS -w '  -> HTTP %{http_code}\n' -X POST $url/tools/get_arm_state -H "$json" -d '{}'
echo '$ curl -X POST /tools/move_to_pose -d {"joints":{"shoulder_lift":2.9}}'
curl -sS -w '  -> HTTP %{http_code}\n' -X POST $url/tools/move_to_pose -H "$auth" -H "$json" \
  -d '{"joints":{"shoulder_lift":2.9}}'

bash scripts/scripted_pick_place.sh "${1:-10}"
echo; echo '$ curl -X POST /tools/move_to_pose   (all arm joints to 0, so the arm does not hide the pad)'
curl -sS -X POST $url/tools/move_to_pose -H "$auth" -H "$json" \
  -d '{"joints":{"shoulder_pan":0,"shoulder_lift":0,"elbow_flex":0,"wrist_flex":0,"wrist_roll":0}}'; echo
sleep 0.5
python scripts/save_camera_frame.py docs/m3_placed.png
echo; echo '$ head -n 3 logs/tool_calls.jsonl (this run)'
tail -n +"$(grep -n '"unauthorized"' logs/tool_calls.jsonl | tail -1 | cut -d: -f1)" \
  logs/tool_calls.jsonl | head -n 4
echo; echo '$ (cube start positions, from the sim log)'; grep -o 'reset: cube at.*' "$tmp/sim.log"
echo; echo '$ (sim and bridge warnings)'; grep -hE 'WARN|ERROR|Traceback' "$tmp/sim.log" "$tmp/bridge.log" || echo none
