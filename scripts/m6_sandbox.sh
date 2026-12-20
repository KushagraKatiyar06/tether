#!/usr/bin/env bash
# Run a command inside an OpenShell sandbox built from the agent image.
#   bash scripts/m6_sandbox.sh strict|open -- <command...>
# Needs the system running (scripts/run_all.sh) for anything that calls the bridge.
# Secrets are NOT passed here: the two providers (tether-llm, tether-bridge) carry them.
cd "$(dirname "$0")/.."
mode="$1"; shift; [ "$1" = "--" ] && shift
case "$mode" in
  strict) policy=policies/agent-strict.yaml ;;
  open)   policy=policies/agent-open-for-comparison.yaml ;;
  *) echo "usage: $0 strict|open -- command..."; exit 2 ;;
esac
set -a; . ./.env; set +a      # only for the non-secret TETHER_LLM_* settings below
exec openshell sandbox create --name "tether-$mode" --from tether-agent:latest \
  --policy "$policy" --provider tether-llm --provider tether-bridge \
  --env "TETHER_LLM_BASE_URL=$TETHER_LLM_BASE_URL" --env "TETHER_LLM_MODEL=$TETHER_LLM_MODEL" \
  --env "TETHER_BRIDGE_URL=http://host.openshell.internal:8765" \
  ${TETHER_KEEP:+} $([ -z "$TETHER_KEEP" ] && echo --no-keep) --no-auto-providers -- "$@"
