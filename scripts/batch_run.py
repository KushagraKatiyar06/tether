"""Run the agent N times and report the real success rate.

    python scripts/batch_run.py --n 10        (needs sim, bridge, .env and the agent venv)

Success is decided by the bridge's cube_on_pad, not by what the model says.
"""
import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]


def bridge(path, url, token, timeout=60):
    return httpx.post(f"{url}{path}", json={}, timeout=timeout,
                      headers={"Authorization": f"Bearer {token}"}).json()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=10)
    parser.add_argument("--task", default="put the cube on the green pad")
    args = parser.parse_args()
    url = os.environ.get("TETHER_BRIDGE_URL", "http://127.0.0.1:8765")
    token = os.environ["TETHER_BRIDGE_TOKEN"]
    out = ROOT / "logs" / f"batch_{datetime.now():%Y%m%d_%H%M%S}.jsonl"
    out.parent.mkdir(exist_ok=True)
    wins = 0
    for run in range(1, args.n + 1):
        bridge("/admin/reset", url, token)
        summary = out.with_suffix(f".run{run}.json")
        started = time.monotonic()
        proc = subprocess.run([sys.executable, "-m", "tether_agent", args.task,
                               "--json-out", str(summary)], cwd=ROOT, capture_output=True, text=True)
        agent = json.loads(summary.read_text()) if summary.exists() else {"stopped": "crashed"}
        summary.unlink(missing_ok=True)
        truth = bridge("/tools/get_arm_state", url, token).get("cube_on_pad") is True
        wins += truth
        row = {"run": run, "success": truth, "seconds": round(time.monotonic() - started, 1),
               **agent, "agent_exit_code": proc.returncode,
               "stderr_tail": proc.stderr.strip().splitlines()[-1:] if proc.returncode > 1 else []}
        with out.open("a") as handle:
            handle.write(json.dumps(row) + "\n")
        print(f"run {run}: {'PASS' if truth else 'FAIL'} ({agent.get('stopped')}, "
              f"{agent.get('steps', '?')} model calls, {row['seconds']} s) {agent.get('answer', '')[:80]}",
              flush=True)
    print(f"\ncube on pad after {wins} of {args.n} runs. Log: {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
