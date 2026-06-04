from __future__ import annotations

from typing import Any, Callable

from contracts.message import Message, validate_message


class MessagePoster:
    def __init__(self, sink: Callable[[str], None] | None = None) -> None:
        self._sink = sink or print
        self.posted: list[dict[str, Any]] = []

    def post_text(
        self,
        channel_id: str,
        user_id: str,
        text: str,
        meta: dict[str, Any] | None = None,
    ) -> None:
        record = {
            "channel_id": channel_id,
            "user_id": user_id,
            "text": text,
            "meta": meta or {},
        }
        self.posted.append(record)
        self._sink(text)

    def post_message(self, message: Message) -> None:
        validate_message(message)
        self.post_text(
            channel_id=message.channel_id,
            user_id=message.user_id,
            text=message.content.text,
            meta={
                "trace_id": message.trace_id,
                "message_id": message.message_id,
                **message.meta,
            },
        )
