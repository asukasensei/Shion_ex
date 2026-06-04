from __future__ import annotations

from typing import Any

from contracts.event import Event, new_event
from contracts.message import Message, message_to_dict
from contracts.response import AgentResponse, response_to_dict


def from_message(
    message: Message,
    *,
    event_type: str | None = None,
    priority: str = "normal",
    source: str = "message_dispatcher",
    payload: dict[str, Any] | None = None,
) -> Event:
    base_payload = {
        "message": message_to_dict(message),
    }
    if payload:
        base_payload.update(payload)
    return new_event(
        type=event_type or message.type,
        payload=base_payload,
        trace_id=message.trace_id,
        source=source,
        priority=priority,
    )


def background_message(message: Message) -> Event:
    return from_message(
        message,
        event_type=message.meta.get("event_type") or message.type,
        priority=message.meta.get("priority", "normal"),
        payload={"meta": message.meta},
    )


def session_write(message: Message, response: AgentResponse) -> Event:
    return new_event(
        type="session_write",
        trace_id=response.trace_id,
        source="message_dispatcher",
        priority="normal",
        payload={
            "user_id": message.user_id,
            "channel_id": message.channel_id,
            "session_id": message.session_id,
            "user_message": message_to_dict(message),
            "agent_response": response_to_dict(response),
        },
    )


def memory_extract(message: Message, response: AgentResponse) -> Event:
    return new_event(
        type="memory_extract",
        trace_id=response.trace_id,
        source="message_dispatcher",
        priority="normal",
        payload={
            "user_id": message.user_id,
            "channel_id": message.channel_id,
            "session_id": message.session_id,
            "dialogue": {
                "user": message.content.text,
                "agent": response.final_text,
            },
            "memory_hints": response.memory_hints,
        },
    )


def favorability_update(message: Message, response: AgentResponse) -> Event:
    return new_event(
        type="favorability_update",
        trace_id=response.trace_id,
        source="message_dispatcher",
        priority="normal",
        payload={
            "user_id": message.user_id,
            "channel_id": message.channel_id,
            "session_id": message.session_id,
            "dialogue": {
                "user": message.content.text,
                "agent": response.final_text,
            },
            "emotion_hint": response.emotion_hint,
            "reply_intent": response.reply_intent,
        },
    )
