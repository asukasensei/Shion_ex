from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from model_use.model import LLMModel, ModelError


DEFAULT_OPENAI_CHAT_URL = "https://api.openai.com/v1/chat/completions"


class OpenAILLM(LLMModel):
    def __init__(self, config: dict[str, Any]) -> None:
        self.config = dict(config)
        self.model = str(self.config.get("model") or "")
        self.url = str(self.config.get("url") or DEFAULT_OPENAI_CHAT_URL)
        self.api_key = str(self.config.get("api_key") or self.config.get("api") or "")
        self.timeout_s = int(self.config.get("timeout_s") or 30)

    def get_response(
        self,
        prompt: dict,
        response_format: dict | None = None,
        stream: bool = False,
    ) -> dict | str:
        if not self.model:
            raise ModelError("llm.model is required")
        if not self.url:
            raise ModelError("llm.url is required")
        if not self.api_key:
            raise ModelError("llm.api_key is required for real model providers")

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": _messages_from_prompt(prompt),
            "stream": False,
        }
        if response_format is not None:
            payload["response_format"] = _provider_response_format(response_format)
        for key in ("temperature", "max_tokens", "top_p"):
            if key in self.config:
                payload[key] = self.config[key]

        return _post_json(self.url, payload, self.api_key, self.timeout_s)


def _messages_from_prompt(prompt: dict[str, Any]) -> list[dict[str, str]]:
    messages: list[dict[str, str]] = []
    system = prompt.get("system") if isinstance(prompt, dict) else None
    if isinstance(system, str) and system.strip():
        messages.append({"role": "system", "content": system})

    raw_messages = prompt.get("messages") if isinstance(prompt, dict) else None
    if isinstance(raw_messages, list):
        for item in raw_messages:
            if not isinstance(item, dict):
                continue
            role = str(item.get("role") or "user")
            content = item.get("content")
            if not isinstance(content, str):
                content = json.dumps(content, ensure_ascii=False)
            messages.append({"role": role, "content": content})
    return messages


def _provider_response_format(response_format: dict[str, Any]) -> dict[str, Any]:
    format_type = response_format.get("type")
    if format_type == "json_object":
        return {"type": "json_object"}
    if format_type == "json_schema":
        return response_format
    return dict(response_format)


def _post_json(url: str, payload: dict[str, Any], api_key: str, timeout_s: int) -> dict[str, Any]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
    }
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            data = response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")[:500]
        raise ModelError(f"llm provider HTTP {error.code}: {detail}") from error
    except urllib.error.URLError as error:
        raise ModelError(f"llm provider request failed: {error.reason}") from error
    try:
        parsed = json.loads(data)
    except json.JSONDecodeError as error:
        raise ModelError("llm provider returned non-JSON response") from error
    if not isinstance(parsed, dict):
        raise ModelError("llm provider returned invalid JSON shape")
    return parsed
