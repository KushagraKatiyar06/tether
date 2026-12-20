#!/usr/bin/env bash
# M6 proof. Starts the system (sim, vision, gate, bridge) with the token from .env,
# then runs one thing inside a sandbox and stops the system again.
#   bash scripts/m6_proof.sh attack strict|open
#   bash scripts/m6_proof.sh agent  strict|open
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a
tmp="$(mktemp -d)"
bash scripts/run_all.sh >"$tmp/run_all.out" 2>&1 &
trap 'kill $(jobs -p) 2>/dev/null; wait' EXIT
for _ in $(seq 90); do grep -q 'system ready' "$tmp/run_all.out" && break; sleep 0.5; done
grep -q 'system ready' "$tmp/run_all.out" || { cat "$tmp/run_all.out"; exit 1; }
case "$1" in
  attack) openshell sandbox delete "tether-$2" >/dev/null 2>&1
          TETHER_KEEP=1 bash scripts/m6_sandbox.sh "$2" -- python /app/attack_demo.py 2>&1 | grep -v 'Pulling\|Extracting'
          echo; echo "\$ openshell logs tether-$2 --source sandbox   (policy decisions)"
          openshell logs "tether-$2" --source sandbox 2>&1 | grep -i -E 'deny|denied|block|allow|landlock|policy' | cut -c1-260
          openshell sandbox delete "tether-$2" >/dev/null 2>&1 ;;
  agent)  bash scripts/m6_sandbox.sh "$2" -- python -m tether_agent "put the cube on the green pad" 2>&1 | grep -v 'Pulling\|Extracting' ;;
esac
echo; echo "bridge calls logged:"; tail -n 3 logs/tool_calls.jsonl | cut -c1-140
