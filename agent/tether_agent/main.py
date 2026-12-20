"""python -m tether_agent "put the cube on the green pad"  [--json-out run.json]"""
import argparse
import json
import os
import sys
from pathlib import Path

import yaml

from tether_agent.llm import OpenAICompatibleProvider
from tether_agent.loop import run_task
from tether_agent.tools import TOOLS, BridgeClient


def load_env_file(path=".env"):
    """Convenience for local runs: fill unset variables from .env. Never overrides."""
    if Path(path).exists():
        for line in Path(path).read_text().splitlines():
            key, _, value = line.partition("=")
            if key and not key.startswith("#"):
                os.environ.setdefault(key.strip(), value.strip())


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tether_agent")
    parser.add_argument("task")
    parser.add_argument("--config", default=os.environ.get("TETHER_AGENT_CONFIG", "config/agent.yaml"))
    parser.add_argument("--json-out")
    args = parser.parse_args(argv)
    load_env_file()
    missing = [k for k in ("TETHER_LLM_BASE_URL", "TETHER_LLM_MODEL", "TETHER_LLM_API_KEY",
                           "TETHER_BRIDGE_TOKEN") if not os.environ.get(k)]
    if missing:
        sys.exit(f"Set these environment variables first: {', '.join(missing)}")
    config = yaml.safe_load(Path(args.config).read_text())
    bridge = BridgeClient(config["tool_timeout_s"])
    outcome = run_task(args.task, OpenAICompatibleProvider(config["llm"]), TOOLS,
                       bridge.call_tool, config)
    print(f"\n{outcome.stopped.upper()} after {outcome.steps} model calls: {outcome.answer}")
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(
            {"stopped": outcome.stopped, "answer": outcome.answer, "steps": outcome.steps,
             "tokens": outcome.tokens}))
    return 0 if outcome.stopped == "answered" else 1


if __name__ == "__main__":
    sys.exit(main())
