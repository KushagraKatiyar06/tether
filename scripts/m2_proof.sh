#!/usr/bin/env bash
# M2 proof: start the sim node, measure rates, move the arm, reset. Real output only.
#   bash scripts/m2_proof.sh | tee docs/m2_proof.txt
cd "$(dirname "$0")/.." && source scripts/env.sh
tmp="$(mktemp -d)"
arm_sim_exe=${ARM_SIM_EXE:-ros2_ws/install/arm_sim/lib/arm_sim/arm_sim_node}
"$arm_sim_exe" >"$tmp/node.log" 2>&1 &
node_pid=$!
trap 'kill -INT $node_pid 2>/dev/null; wait $node_pid 2>/dev/null' EXIT
sleep 3

run() { echo; echo "\$ $*"; [ -n "$ARM_SIM_EXE" ] && echo "at=$(date +%s.%N)"; "$@" 2>&1; }
joints() { run timeout 15 ros2 topic echo --once /joint_states --field position; }

run ros2 topic list
topics=(/joint_states /overhead_camera/image /cube_pose)
for i in "${!topics[@]}"; do
  PYTHONUNBUFFERED=1 timeout 10 ros2 topic hz "${topics[$i]}" >"$tmp/hz$i" 2>&1 &
  hz_pids[$i]=$!
done
wait "${hz_pids[@]}"
for i in "${!topics[@]}"; do
  echo; echo "\$ ros2 topic hz ${topics[$i]}   (last report of a 10 s run)"; tail -n 2 "$tmp/hz$i"
done

joints
run python scripts/save_camera_frame.py docs/m2_camera_home.png
run timeout 15 ros2 topic pub --once /arm_cmd_gated sensor_msgs/msg/JointState \
  "{name: [shoulder_pan, shoulder_lift, elbow_flex], position: [0.6, -0.4, 0.5], velocity: [0.8, 0.8, 0.8]}"
run timeout 15 ros2 topic pub --once /sim/intruder std_msgs/msg/String "{data: enter}"
sleep 4
joints
run python scripts/save_camera_frame.py docs/m2_camera_moved.png
run timeout 15 ros2 service call /sim/reset std_srvs/srv/Trigger
sleep 1
joints
echo; echo "\$ (node log)"; cat "$tmp/node.log"
