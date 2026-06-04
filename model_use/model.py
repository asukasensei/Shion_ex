from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from config.config import Config
from contracts.errors import ShionError
from storage_client.file_store import FileStore


class ModelError(ShionError):
    """Raised when a model provider cannot be created or invoked."""


class LLMModel:
    def get_response(
        self,
        prompt: dict,
        response_format: dict | None = None,
        stream: bool = False,
    ) -> dict | str:
        raise NotImplementedError


class EmbeddingModel:
    def embed(self, text: str) -> list[float]:
        raise NotImplementedError


class TTSModel:
    def synthesize(self, text: str, voice_config: dict) -> str:
        raise NotImplementedError


class MockLLM(LLMModel):
    def __init__(self, config: dict[str, Any] | None = None) -> None:
        self.config = config or {}

    def get_response(
        self,
        prompt: dict,
        response_format: dict | None = None,
        stream: bool = False,
    ) -> dict | str:
        text = _last_user_text(prompt) or self.config.get("default_response") or "I am here."
        return {
            "final_response": f"[mock] {text}",
            "is_task": False,
            "emotion_hint": {"mood": "neutral", "expression": "soft_smile"},
            "reply_intent": "mock",
            "meta": {"provider": "mock", "stream": bool(stream)},
        }


class MockEmbedding(EmbeddingModel):
    def __init__(self, config: dict[str, Any] | None = None) -> None:
        self.config = config or {}
        self.dimension = int(self.config.get("dimension") or 8)

    def embed(self, text: str) -> list[float]:
        digest = hashlib.sha256(text.encode("utf-8")).digest()
        values: list[float] = []
        for index in range(self.dimension):
            byte = digest[index % len(digest)]
            values.append(round((byte / 255.0) * 2.0 - 1.0, 6))
        return values


class MockTTS(TTSModel):
    def __init__(self, config: dict[str, Any] | None = None) -> None:
        self.config = config or {}
        output_dir = self.config.get("output_dir") or ".output/tts"
        self.output_dir = Path(output_dir).resolve()
        self.file_store = FileStore()

    def synthesize(self, text: str, voice_config: dict) -> str:
        filename = hashlib.sha256((text + json.dumps(voice_config, sort_keys=True)).encode("utf-8")).hexdigest()[:16]
        path = self.output_dir / f"mock-{filename}.txt"
        self.file_store.atomic_write_text(str(path), text)
        return str(path)


class ModelRegistry:
    def __init__(self, config: Config | None = None) -> None:
        self.config = config or Config()
        self._loaded = False
        self._llm: LLMModel | None = None
        self._embedding: EmbeddingModel | None = None
        self._tts: TTSModel | None = None

    def get_llm(self) -> LLMModel:
        if self._llm is None:
            self._ensure_config()
            self._llm = _build_llm(self.config.get_llm_provider())
        return self._llm

    def get_embedding(self) -> EmbeddingModel:
        if self._embedding is None:
            self._ensure_config()
            self._embedding = _build_embedding(self.config.get_embedding())
        return self._embedding

    def get_tts(self) -> TTSModel:
        if self._tts is None:
            self._ensure_config()
            self._tts = _build_tts(self.config.get_tts())
        return self._tts

    def _ensure_config(self) -> None:
        if not self._loaded:
            self.config.load()
            self._loaded = True


def _build_llm(config: dict[str, Any]) -> LLMModel:
    provider = _provider(config)
    if provider in {"mock", "fake", "test"}:
        return MockLLM(config)
    if provider == "openai":
        from model_use.llm.openai import OpenAILLM

        return OpenAILLM(config)
    if provider == "deepseek":
        from model_use.llm.deepseek import DeepSeekLLM

        return DeepSeekLLM(config)
    if provider == "qwen":
        from model_use.llm.qwen import QwenLLM

        return QwenLLM(config)
    raise ModelError(f"unsupported llm provider: {provider}")


def _build_embedding(config: dict[str, Any]) -> EmbeddingModel:
    provider = _provider(config)
    if provider in {"mock", "fake", "test"}:
        return MockEmbedding(config)
    if provider in {"qwen", "openai-compatible"}:
        from model_use.embedding.qwen import QwenEmbedding

        return QwenEmbedding(config)
    raise ModelError(f"unsupported embedding provider: {provider}")


def _build_tts(config: dict[str, Any]) -> TTSModel:
    provider = _provider(config)
    if provider in {"mock", "fake", "test"}:
        return MockTTS(config)
    if provider == "openai":
        from model_use.tts.openai import OpenAITTS

        return OpenAITTS(config)
    if provider == "qwen":
        from model_use.tts.qwen import QwenTTS

        return QwenTTS(config)
    if provider == "doubao":
        from model_use.tts.doubao import DoubaoTTS

        return DoubaoTTS(config)
    raise ModelError(f"unsupported tts provider: {provider}")


def _provider(config: dict[str, Any]) -> str:
    provider = str(config.get("provider") or "").strip().lower()
    if not provider:
        raise ModelError("model provider is empty")
    return provider


def _last_user_text(prompt: dict[str, Any]) -> str:
    messages = prompt.get("messages") if isinstance(prompt, dict) else None
    if not isinstance(messages, list):
        return ""
    for message in reversed(messages):
        if not isinstance(message, dict):
            continue
        if message.get("role") == "user" and isinstance(message.get("content"), str):
            return message["content"]
    return ""
