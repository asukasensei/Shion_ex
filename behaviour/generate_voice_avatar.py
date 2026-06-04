from __future__ import annotations

import re
from typing import Any

from contracts.presentation import AvatarPlan, PresentationPlan, TextChunk, VoicePlan
from contracts.response import AgentResponse, validate_agent_response


class BehaviourPlanner:
    def __init__(self, config: dict[str, Any] | None = None) -> None:
        self.config = config or {}

    def build_plan(
        self,
        response: AgentResponse,
        chunks: list[TextChunk],
        channel_id: str,
    ) -> PresentationPlan:
        validate_agent_response(response)
        normalized_chunks = _normalize_chunks(chunks, response.final_text)
        voice_enabled = self.should_generate_voice(channel_id, response)
        avatar_enabled = self.should_update_avatar(channel_id, response)
        return PresentationPlan(
            trace_id=response.trace_id,
            channel_id=channel_id,
            voice=VoicePlan(
                enabled=voice_enabled,
                chunks=normalized_chunks,
                voice_config=self._voice_config(response, channel_id),
            ),
            avatar=AvatarPlan(
                enabled=avatar_enabled,
                expression=self._expression(response),
                motion=self._motion(response),
                display_text=response.final_text,
                duration_ms=self._duration_ms(response.final_text),
            ),
        )

    def should_generate_voice(self, channel_id: str, response: AgentResponse) -> bool:
        validate_agent_response(response)
        if not response.final_text.strip():
            return False
        voice_config = self.config.get("voice", {})
        if voice_config.get("enabled") is False:
            return False
        disabled = set(voice_config.get("disabled_channels", ["qq", "api"]))
        if channel_id in disabled:
            return False
        enabled_channels = voice_config.get("enabled_channels")
        if enabled_channels is not None:
            return channel_id in set(enabled_channels)
        return channel_id in {"cli", "avatar", "gui"}

    def should_update_avatar(self, channel_id: str, response: AgentResponse) -> bool:
        validate_agent_response(response)
        avatar_config = self.config.get("avatar", {})
        if avatar_config.get("enabled") is False:
            return False
        disabled = set(avatar_config.get("disabled_channels", ["api"]))
        if channel_id in disabled:
            return False
        enabled_channels = avatar_config.get("enabled_channels")
        if enabled_channels is not None:
            return channel_id in set(enabled_channels)
        return channel_id in {"cli", "avatar", "gui", "qq"}

    def plan(
        self,
        response: AgentResponse,
        chunks: list[TextChunk] | None = None,
        channel_id: str | None = None,
    ) -> PresentationPlan:
        return self.build_plan(
            response,
            chunks or _split_text(response.final_text),
            channel_id or self.config.get("default_channel_id", "cli"),
        )

    def _voice_config(self, response: AgentResponse, channel_id: str) -> dict[str, Any]:
        voice_config = dict(self.config.get("voice", {}))
        voice_config.update(
            {
                "trace_id": response.trace_id,
                "response_id": response.message_id,
                "channel_id": channel_id,
                "emotion_hint": dict(response.emotion_hint),
            }
        )
        return voice_config

    def _expression(self, response: AgentResponse) -> str:
        hint = response.emotion_hint or {}
        direct = hint.get("expression") or hint.get("avatar_expression")
        if isinstance(direct, str) and direct.strip():
            return _safe_name(direct, default="neutral")
        mood = hint.get("mood") or hint.get("emotion") or response.reply_intent
        return _expression_from_mood(str(mood or ""))

    def _motion(self, response: AgentResponse) -> str | None:
        hint = response.emotion_hint or {}
        direct = hint.get("motion") or hint.get("avatar_motion")
        if isinstance(direct, str) and direct.strip():
            return _safe_name(direct, default="idle")
        if response.is_task or response.reply_intent == "task":
            return "think"
        if response.reply_intent in {"comfort", "encourage"}:
            return "nod"
        return None

    def _duration_ms(self, text: str) -> int | None:
        if not text.strip():
            return None
        return max(1500, min(12000, len(text.strip()) * 80))


def _normalize_chunks(chunks: list[TextChunk], fallback_text: str) -> list[TextChunk]:
    source_chunks = chunks or _split_text(fallback_text)
    normalized: list[TextChunk] = []
    for index, chunk in enumerate(source_chunks):
        if not isinstance(chunk, TextChunk):
            raise TypeError("chunks must contain TextChunk objects")
        text = chunk.text.strip()
        if text:
            normalized.append(TextChunk(index=index, text=text, pause_ms=max(0, int(chunk.pause_ms or 0))))
    return normalized


def _split_text(text: str, max_chunk_chars: int = 50) -> list[TextChunk]:
    normalized = (text or "").strip()
    if not normalized:
        return []
    pieces = re.split(r"(?<=[.!?;:])\s+|\n+", normalized)
    chunks: list[str] = []
    for piece in pieces:
        piece = piece.strip()
        if not piece:
            continue
        while len(piece) > max_chunk_chars:
            chunks.append(piece[:max_chunk_chars].strip())
            piece = piece[max_chunk_chars:].strip()
        if piece:
            chunks.append(piece)
    return [TextChunk(index=index, text=chunk, pause_ms=250) for index, chunk in enumerate(chunks)]


def _expression_from_mood(mood: str) -> str:
    lowered = mood.lower()
    if any(token in lowered for token in ("happy", "smile", "gentle", "warm", "encourage", "comfort")):
        return "smile"
    if any(token in lowered for token in ("sad", "sorry", "down")):
        return "sad"
    if any(token in lowered for token in ("angry", "annoyed")):
        return "angry"
    if any(token in lowered for token in ("surprise", "surprised")):
        return "surprised"
    if any(token in lowered for token in ("focus", "task", "serious")):
        return "serious"
    return "neutral"


def _safe_name(value: str, *, default: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "_", value.strip().lower()).strip("_")
    return cleaned or default
