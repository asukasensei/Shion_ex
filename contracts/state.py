from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from contracts.message import MediaItem, Message


@dataclass(frozen=True)
class MessageState:
    trace_id: str
    user_id: str
    channel_id: str
    session_id: str
    current_message: Message
    section: list[dict[str, Any]] = field(default_factory=list)
    recent: list[dict[str, Any]] = field(default_factory=list)
    related_memory: list[dict[str, Any]] = field(default_factory=list)
    diary: str | None = None
    intent: dict[str, Any] | None = None
    favorability: dict[str, Any] = field(default_factory=dict)
    media: list[MediaItem] = field(default_factory=list)
    time_now: str = ""
    runtime_meta: dict[str, Any] = field(default_factory=dict)
