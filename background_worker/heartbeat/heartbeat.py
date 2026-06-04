from __future__ import annotations

from contracts.message import Message
from message.message_factory import from_heartbeat


class Heartbeat:
    def build_candidate(self, reason: dict) -> dict:
        kind = reason.get("kind") or "idle_check"
        text = reason.get("text")
        if not text:
            if kind == "screenshot":
                text = "I noticed something changed on screen. Should we look at it together?"
            else:
                text = "I was thinking of you for a moment. Want to talk a little?"
        return {
            "text": text,
            "user_id": reason.get("user_id", "01"),
            "channel_id": reason.get("channel_id", "cli"),
            "session_id": reason.get("session_id", "default"),
            "trace_id": reason.get("trace_id"),
            "meta": {"heartbeat_reason": reason},
        }

    def to_message(self, candidate: dict) -> Message:
        return from_heartbeat(
            str(candidate.get("text") or ""),
            user_id=str(candidate.get("user_id") or "01"),
            channel_id=str(candidate.get("channel_id") or "cli"),
            session_id=str(candidate.get("session_id") or "default"),
            trace_id=candidate.get("trace_id"),
            meta=dict(candidate.get("meta") or {}),
        )
