from __future__ import annotations

from collections import deque
from collections.abc import Callable, Iterable
from typing import Any

from channel.base import ChannelAdapter
from contracts.errors import ValidationError
from contracts.message import Message, validate_message
from message.message_factory import from_user_text


class QQChannel(ChannelAdapter):
    channel_id = "qq"

    def __init__(
        self,
        inbound: Iterable[dict[str, Any] | Message] | None = None,
        *,
        sender: Callable[[str, str, dict[str, Any]], None] | None = None,
    ) -> None:
        super().__init__()
        self._inbound: deque[dict[str, Any] | Message] = deque(inbound or [])
        self._sender = sender
        self.sent: list[dict[str, Any]] = []

    def poll(self) -> list[Message]:
        if not self.is_running:
            return []
        messages: list[Message] = []
        while self._inbound:
            messages.append(self._to_message(self._inbound.popleft()))
        return messages

    def send(self, user_id: str, text: str, meta: dict[str, Any] | None = None) -> None:
        if not isinstance(user_id, str) or not user_id.strip():
            raise ValidationError("user_id must be a non-empty string")
        if not isinstance(text, str) or not text.strip():
            raise ValidationError("text must be a non-empty string")
        payload = {
            "channel_id": self.channel_id,
            "user_id": user_id.strip(),
            "text": text,
            "meta": meta or {},
        }
        self.sent.append(payload)
        if self._sender is not None:
            self._sender(payload["user_id"], payload["text"], payload["meta"])

    def enqueue_mock_message(
        self,
        text: str,
        *,
        user_id: str = "qq-user",
        meta: dict[str, Any] | None = None,
    ) -> None:
        self._inbound.append({"text": text, "user_id": user_id, "meta": meta or {}})

    def _to_message(self, item: dict[str, Any] | Message) -> Message:
        if isinstance(item, Message):
            validate_message(item)
            return item
        if not isinstance(item, dict):
            raise ValidationError("QQ inbound item must be a dict or Message")
        text = item.get("text", "")
        user_id = item.get("user_id", "qq-user")
        session_id = item.get("session_id", "default")
        trace_id = item.get("trace_id")
        meta = {
            "adapter": "qq",
            "raw": item.get("raw", {}),
            **(item.get("meta") or {}),
        }
        return from_user_text(
            text,
            user_id=user_id,
            channel_id=self.channel_id,
            session_id=session_id,
            trace_id=trace_id,
            meta=meta,
        )
