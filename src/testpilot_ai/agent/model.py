"""Model clients. A model is anything that turns a prompt into a JSON string."""

import json
import os
import time
import urllib.error
import urllib.request
from typing import Protocol

from testpilot_ai.agent.actions import Action

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GEMINI_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)


class ModelError(RuntimeError):
    """The model could not be reached or gave no usable reply."""


class Model(Protocol):
    def complete(self, system: str, prompt: str) -> str: ...


# Groq strict mode needs every property required; null means "not used".
STRICT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["action", "index", "text"],
    "properties": {
        "action": Action.model_json_schema()["properties"]["action"],
        "index": {"type": ["integer", "null"]},
        "text": {"type": ["string", "null"]},
    },
}


def _key(name: str) -> str:
    key = os.environ.get(name, "").strip()
    if not key:
        raise ModelError(f"set the {name} environment variable")
    return key


def _post(url: str, headers: dict[str, str], body: dict) -> dict:
    """POST JSON. Wait and retry on a rate limit (429) or overload (503)."""
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode(),
        # Groq's firewall can block Python's default User-Agent.
        headers={
            "Content-Type": "application/json",
            "User-Agent": "testpilot-ai/0.1",
            **headers,
        },
    )
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code in (429, 503) and attempt < 2:
                time.sleep(30)
                continue
            detail = error.read().decode(errors="replace")[:500]
            raise ModelError(f"HTTP {error.code}: {detail}") from error
        except (OSError, ValueError) as error:
            raise ModelError(f"model call failed: {error!r}") from error
    raise ModelError("model call failed")  # not reachable


class GroqModel:
    def __init__(self, model: str = "openai/gpt-oss-20b") -> None:
        self.model = model
        self._api_key = _key("GROQ_API_KEY")
        self.reset_usage()

    def reset_usage(self) -> None:
        self.usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}

    def complete(self, system: str, prompt: str) -> str:
        data = _post(
            GROQ_URL,
            {"Authorization": f"Bearer {self._api_key}"},
            {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
                "reasoning_effort": "low",  # fewer tokens per step
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "action",
                        "strict": True,
                        "schema": STRICT_SCHEMA,
                    },
                },
            },
        )
        usage = data.get("usage", {})
        for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
            self.usage[key] += int(usage.get(key, 0) or 0)
        try:
            return data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as error:
            raise ModelError(f"unexpected reply: {error!r}") from error


class GeminiModel:
    def __init__(self, model: str = "gemini-3.5-flash-lite") -> None:
        self.model = model
        self._api_key = _key("GEMINI_API_KEY")
        self.reset_usage()

    def reset_usage(self) -> None:
        self.usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}

    def complete(self, system: str, prompt: str) -> str:
        data = _post(
            GEMINI_URL.format(model=self.model),
            {"x-goog-api-key": self._api_key},
            {
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": {
                    "responseMimeType": "application/json",
                    "responseJsonSchema": Action.model_json_schema(),
                },
            },
        )
        usage = data.get("usageMetadata", {})
        prompt_tokens = int(usage.get("promptTokenCount", 0) or 0)
        completion_tokens = int(usage.get("candidatesTokenCount", 0) or 0)
        self.usage["prompt_tokens"] += prompt_tokens
        self.usage["completion_tokens"] += completion_tokens
        self.usage["total_tokens"] += prompt_tokens + completion_tokens
        try:
            parts = data["candidates"][0]["content"]["parts"]
            return "".join(part.get("text", "") for part in parts)
        except (KeyError, IndexError, TypeError, AttributeError) as error:
            raise ModelError(f"unexpected reply: {error!r}") from error
