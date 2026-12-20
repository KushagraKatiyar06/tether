#!/usr/bin/env bash
# Pick and place with curl only, no LLM. Needs the sim and the bridge running.
#   TETHER_BRIDGE_TOKEN=... bash scripts/scripted_pick_place.sh [runs]
set -u
runs="${1:-1}"
url="${TETHER_BRIDGE_URL:-http://127.0.0.1:8765}"
call() {  # call PATH: prints the request and the real reply
  echo "\$ curl -X POST $1" >&2
  curl -sS -m 60 -X POST "$url$1" -H "Authorization: Bearer $TETHER_BRIDGE_TOKEN" \
    -H 'Content-Type: application/json' -d '{}'
}
show() { local reply; reply="$(call "$1")"; echo "$reply" >&2; echo "$reply"; }

passed=0
for i in $(seq "$runs"); do
  echo "=== run $i of $runs" >&2
  show /admin/reset >/dev/null
  show /tools/get_arm_state >/dev/null
  show /tools/pick_cube >/dev/null
  show /tools/place_cube >/dev/null
  if show /tools/get_arm_state | grep -q '"cube_on_pad":true'; then
    passed=$((passed + 1)); echo "run $i: PASS" >&2
  else
    echo "run $i: FAIL" >&2
  fi
done
echo "cube on pad in $passed of $runs runs"
