from __future__ import annotations

from typing import Any

from model_use.llm.openai import OpenAILLM


DEFAULT_QWEN_CHAT_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions"


class QwenLLM(OpenAILLM):
    def __init__(self, config: dict[str, Any]) -> None:
        merged = dict(config)
        merged["url"] = merged.get("url") or DEFAULT_QWEN_CHAT_URL
        super().__init__(merged)
