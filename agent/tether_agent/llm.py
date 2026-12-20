"""Model access. ChatProvider is the only thing the loop knows; NaviGator is configuration."""
import json
import os
import time
from dataclasses import dataclass, field
from typing import Protocol

from openai import APIStatusError, OpenAI

RETRY_STATUS = {408, 429, 500, 502, 503}


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict


@dataclass
class Reply:
    content: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    message: dict = field(default_factory=dict)  # as sent back to the model next turn
    tokens: int = 0


class ChatProvider(Protocol):
    def complete(self, messages: list[dict], tools: list[dict]) -> Reply: ...


class OpenAICompatibleProvider:
    """Any OpenAI-style endpoint. Reads TETHER_LLM_BASE_URL, _MODEL and _API_KEY."""

    def __init__(self, settings, sleep=time.sleep):
        self.settings, self.sleep = settings, sleep
        self.model = os.environ["TETHER_LLM_MODEL"]
        self.client = OpenAI(base_url=os.environ["TETHER_LLM_BASE_URL"],
                             api_key=os.environ["TETHER_LLM_API_KEY"], max_retries=0, timeout=90)

    def complete(self, messages, tools):
        for attempt in range(1, self.settings["max_attempts"] + 1):
            try:
                response = self.client.chat.completions.create(
                    model=self.model, messages=messages, tools=tools,
                    temperature=self.settings["temperature"])
                break
            except APIStatusError as error:
                # A used-up budget also answers 429, but waiting never fixes it.
                retryable = (error.status_code in RETRY_STATUS
                             and "budget" not in str(error).lower())
                if not retryable or attempt == self.settings["max_attempts"]:
                    raise
                self.sleep(self.settings["backoff_s"] * 2 ** (attempt - 1))
        message = response.choices[0].message
        calls = [ToolCall(c.id, c.function.name, _parse(c.function.arguments))
                 for c in message.tool_calls or []]
        return Reply(message.content or "", calls, message.model_dump(exclude_none=True),
                     response.usage.total_tokens if response.usage else 0)


def _parse(text):
    try:
        value = json.loads(text or "{}")
        return value if isinstance(value, dict) else {"_invalid": text}
    except json.JSONDecodeError:
        return {"_invalid": text}
