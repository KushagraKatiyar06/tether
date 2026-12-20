#!/usr/bin/env bash
# N pick-and-place runs with the agent inside the STRICT sandbox.
#   bash scripts/m6_batch.sh 10
# The host resets the simulation before each run and judges the result afterwards
# (cube_on_pad from the bridge), because the strict policy forbids /admin/reset for the agent.
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a
n="${1:-10}"; tmp="$(mktemp -d)"; out="logs/m6_batch_$(date +%Y%m%d_%H%M%S).jsonl"
bash scripts/run_all.sh >"$tmp/run_all.out" 2>&1 &
trap 'kill $(jobs -p) 2>/dev/null; wait' EXIT
for _ in $(seq 90); do grep -q 'system ready' "$tmp/run_all.out" && break; sleep 0.5; done
grep -q 'system ready' "$tmp/run_all.out" || { cat "$tmp/run_all.out"; exit 1; }
call() { curl -s -m 30 -X POST "http://127.0.0.1:8765$1" -H "Authorization: Bearer $TETHER_BRIDGE_TOKEN" -H 'Content-Type: application/json' -d '{}'; }
passed=0
for i in $(seq "$n"); do
  call /admin/reset >/dev/null; sleep 1
  start=$(date +%s.%N)
  answer=$(bash scripts/m6_sandbox.sh strict -- python -m tether_agent "put the cube on the green pad" 2>&1 | tail -n 3 | grep -E 'ANSWERED|STOPPED|FAILED|GAVE' | head -1)
  secs=$(printf '%.1f' "$(echo "$(date +%s.%N) - $start" | bc)")
  on_pad=$(call /tools/get_arm_state | python3 -c "import json,sys;print(json.load(sys.stdin)['cube_on_pad'])")
  [ "$on_pad" = True ] && { verdict=PASS; passed=$((passed+1)); } || verdict=FAIL
  echo "run $i: $verdict (${secs} s, incl. sandbox start) ${answer:0:90}"
  printf '{"run": %s, "cube_on_pad": %s, "seconds": %s}\n' "$i" "$(echo $on_pad | tr A-Z a-z)" "$secs" >> "$out"
done
echo; echo "cube on pad after $passed of $n runs, agent inside the strict sandbox. Log: $out"
