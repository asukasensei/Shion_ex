from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from contracts.errors import ValidationError

MESSAGE_SOURCES = {"user", "agent", "subagent", "heartbeat", "system", "channel"}
MESSAGE_TARGETS = {"agent", "user", "subagent", "background"}
MESSAGE_TYPES = {"text", "voice", "media", "task_result", "heartbeat", "system"}
MEDIA_TYPES = {"image", "audio", "video", "file", "screenshot"}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex}"


def _require_non_empty_string(value: Any, field_name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{field_name} must be a non-empty string")


@dataclass
class MediaItem:
    media_id: str
    media_type: str
    path: str | None = None
    url: str | None = None
    mime_type: str | None = None
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class MessageContent:
    text: str = ""
    media: list[MediaItem] = field(default_factory=list)


@dataclass
class Message:
    message_id: str
    trace_id: str
    parent_id: str | None
    source: str
    target: str
    type: str
    user_id: str
    channel_id: str
    session_id: str
    content: MessageContent
    created_at: str
    meta: dict[str, Any] = field(default_factory=dict)


def validate_media_item(media: MediaItem) -> None:
    if not isinstance(media, MediaItem):
        raise ValidationError("media item must be a MediaItem")
    _require_non_empty_string(media.media_id, "media_id")
    if media.media_type not in MEDIA_TYPES:
        raise ValidationError(f"media_type must be one of {sorted(MEDIA_TYPES)}")
    if media.path is not None and not isinstance(media.path, str):
        raise ValidationError("path must be a string or None")
    if media.url is not None and not isinstance(media.url, str):
        raise ValidationError("url must be a string or None")
    if media.mime_type is not None and not isinstance(media.mime_type, str):
        raise ValidationError("mime_type must be a string or None")
    if not isinstance(media.meta, dict):
        raise ValidationError("media.meta must be a dict")


def validate_message_content(content: MessageContent) -> None:
    if not isinstance(content, MessageContent):
        raise ValidationError("content must be a MessageContent")
    if not isinstance(content.text, str):
        raise ValidationError("content.text must be a string")
    if not isinstance(content.media, list):
        raise ValidationError("content.media must be a list")
    for media in content.media:
        validate_media_item(media)


def validate_message(message: Message) -> None:
    if not isinstance(message, Message):
        raise ValidationError("message must be a Message")
    _require_non_empty_string(message.message_id, "message_id")
    _require_non_empty_string(message.trace_id, "trace_id")
    if message.parent_id is not None and not isinstance(message.parent_id, str):
        raise ValidationError("parent_id must be a string or None")
    if message.source not in MESSAGE_SOURCES:
        raise ValidationError(f"source must be one of {sorted(MESSAGE_SOURCES)}")
    if message.target not in MESSAGE_TARGETS:
        raise ValidationError(f"target must be one of {sorted(MESSAGE_TARGETS)}")
    if message.type not in MESSAGE_TYPES:
        raise ValidationError(f"type must be one of {sorted(MESSAGE_TYPES)}")
    _require_non_empty_string(message.user_id, "user_id")
    _require_non_empty_string(message.channel_id, "channel_id")
    _require_non_empty_string(message.session_id, "session_id")
    _require_non_empty_string(message.created_at, "created_at")
    validate_message_content(message.content)
    if message.type != "media" and not message.content.text.strip() and not message.content.media:
        raise ValidationError("non-media messages require text or media content")
    if not isinstance(message.meta, dict):
        raise ValidationError("meta must be a dict")


def new_message(
    *,
    source: str,
    target: str,
    type: str,
    content: str | MessageContent,
    user_id: str,
    channel_id: str,
    session_id: str = "default",
    trace_id: str | None = None,
    parent_id: str | None = None,
    message_id: str | None = None,
    created_at: str | None = None,
    meta: dict[str, Any] | None = None,
) -> Message:
    if isinstance(content, str):
        message_content = MessageContent(text=content)
    else:
        message_content = content
    message = Message(
        message_id=message_id or _new_id("msg"),
        trace_id=trace_id or _new_id("trace"),
        parent_id=parent_id,
        source=source,
        target=target,
        type=type,
        user_id=user_id,
        channel_id=channel_id,
        session_id=session_id,
        content=message_content,
        created_at=created_at or _now_iso(),
        meta=meta or {},
    )
    validate_message(message)
    return message


def message_to_dict(message: Message) -> dict[str, Any]:
    validate_message(message)
    return asdict(message)


def message_from_dict(data: dict[str, Any]) -> Message:
    if not isinstance(data, dict):
        raise ValidationError("message data must be a dict")
    content_data = data.get("content")
    if not isinstance(content_data, dict):
        raise ValidationError("message.content must be a dict")
    media_items = [
        MediaItem(
            media_id=item.get("media_id", ""),
            media_type=item.get("media_type", ""),
            path=item.get("path"),
            url=item.get("url"),
            mime_type=item.get("mime_type"),
            meta=item.get("meta") or {},
        )
        for item in content_data.get("media", [])
    ]
    message = Message(
        message_id=data.get("message_id", ""),
        trace_id=data.get("trace_id", ""),
        parent_id=data.get("parent_id"),
        source=data.get("source", ""),
        target=data.get("target", ""),
        type=data.get("type", ""),
        user_id=data.get("user_id", ""),
        channel_id=data.get("channel_id", ""),
        session_id=data.get("session_id", ""),
        content=MessageContent(text=content_data.get("text", ""), media=media_items),
        created_at=data.get("created_at", ""),
        meta=data.get("meta") or {},
    )
    validate_message(message)
    return message
