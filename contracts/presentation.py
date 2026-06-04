from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class TextChunk:
    index: int
    text: str
    pause_ms: int = 0


@dataclass
class VoicePlan:
    enabled: bool
    chunks: list[TextChunk] = field(default_factory=list)
    voice_config: dict[str, Any] = field(default_factory=dict)


@dataclass
class AvatarPlan:
    enabled: bool
    expression: str = "neutral"
    motion: str | None = None
    display_text: str = ""
    duration_ms: int | None = None


@dataclass
class PresentationPlan:
    trace_id: str
    channel_id: str
    voice: VoicePlan
    avatar: AvatarPlan
    created_at: str = field(default_factory=_now_iso)
