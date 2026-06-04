from __future__ import annotations

import builtins

from contracts.errors import ValidationError
from contracts.message import Message
from message.message_bus import MessageBus
from message.message_factory import from_user_text


def read_text() -> str:
    return builtins.input("> ")


def build_user_message(text: str, user_id: str, channel_id: str = "cli") -> Message:
    normalized = _normalize_text(text)
    return from_user_text(normalized, user_id=user_id, channel_id=channel_id)


def push_user_text(
    text: str,
    bus: MessageBus,
    *,
    user_id: str,
    channel_id: str = "cli",
) -> Message:
    message = build_user_message(text, user_id=user_id, channel_id=channel_id)
    bus.push(message)
    return message


def _normalize_text(text: str) -> str:
    if not isinstance(text, str):
        raise ValidationError("text must be a string")
    normalized = text.strip()
    if not normalized:
        raise ValidationError("text must not be empty")
    return normalized
