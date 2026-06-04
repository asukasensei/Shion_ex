from __future__ import annotations

from typing import Any

from model_use.llm.openai import OpenAILLM


DEFAULT_DEEPSEEK_CHAT_URL = "https://api.deepseek.com/chat/completions"


class DeepSeekLLM(OpenAILLM):
    def __init__(self, config: dict[str, Any]) -> None:
        merged = dict(config)
        merged["url"] = merged.get("url") or DEFAULT_DEEPSEEK_CHAT_URL
        super().__init__(merged)
