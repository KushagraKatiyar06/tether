"""The agent loop: model -> tool calls -> results -> model, until it answers or must stop."""
import json
import time
from dataclasses import dataclass, field


@dataclass
class Outcome:
    answer: str = ""
    stopped: str = "answered"   # answered | max_steps | repeated_errors | safety
    steps: int = 0
    tokens: int = 0
    transcript: list = field(default_factory=list)


def run_task(task, provider, tools, call_tool, config, sleep=time.sleep, log=print):
    messages = [{"role": "system", "content": config["system_prompt"]},
                {"role": "user", "content": task}]
    out, errors_in_a_row, safety_waits = Outcome(transcript=messages), 0, 0
    for _ in range(config["max_steps"]):
        reply = provider.complete(messages, tools)
        out.steps += 1
        out.tokens += reply.tokens
        messages.append(reply.message or {"role": "assistant", "content": reply.content})
        if not reply.tool_calls:
            out.answer = reply.content
            return out
        for call in reply.tool_calls:
            result = call_tool(call.name, call.arguments)
            log(f"  {call.name}({json.dumps(call.arguments)}) -> {json.dumps(result)[:200]}")
            failed = result.get("ok") is False
            errors_in_a_row = errors_in_a_row + 1 if failed else 0
            if result.get("error") == "safety_stop":
                safety_waits += 1
                if safety_waits > config["max_safety_waits"]:
                    out.stopped = "safety"
                    return out
                sleep(config["safety_wait_s"])  # bounded wait, then the model may retry
            messages.append({"role": "tool", "tool_call_id": call.id,
                             "content": json.dumps(result)})
        if errors_in_a_row >= config["max_consecutive_errors"]:
            out.stopped = "repeated_errors"
            return out
    out.stopped = "max_steps"
    return out
