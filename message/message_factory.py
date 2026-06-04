from __future__ import annotations

from typing import Any

from contracts.message import MediaItem, Message, MessageContent, new_message
from contracts.task import TaskResult, task_result_to_message


def from_user_text(
    text: str,
    user_id: str,
    channel_id: str,
    *,
    session_id: str = "default",
    trace_id: str | None = None,
    meta: dict[str, Any] | None = None,
) -> Message:
    return new_message(
        source="user",
        target="agent",
        type="text",
        content=text,
        user_id=user_id,
        channel_id=channel_id,
        session_id=session_id,
        trace_id=trace_id,
        meta=meta,
    )


def from_voice_text(
    text: str,
    media: list[MediaItem],
    user_id: str,
    channel_id: str,
    *,
    session_id: str = "default",
    trace_id: str | None = None,
    meta: dict[str, Any] | None = None,
) -> Message:
    return new_message(
        source="user",
        target="agent",
        type="voice",
        content=MessageContent(text=text, media=media),
        user_id=user_id,
        channel_id=channel_id,
        session_id=session_id,
        trace_id=trace_id,
        meta=meta,
    )


def from_heartbeat(
    text: str,
    user_id: str,
    meta: dict[str, Any],
    *,
    channel_id: str = "cli",
    session_id: str = "default",
    trace_id: str | None = None,
) -> Message:
    return new_message(
        source="heartbeat",
        target="agent",
        type="heartbeat",
        content=text,
        user_id=user_id,
        channel_id=channel_id,
        session_id=session_id,
        trace_id=trace_id,
        meta=meta,
    )


def from_task_result(result: TaskResult) -> Message:
    return task_result_to_message(result)
