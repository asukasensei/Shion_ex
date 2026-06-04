from __future__ import annotations

from typing import Any

from memory.recent_storage.handle_recent import build_session_record, compress_session_records, should_compress_session
from memory.recent_storage.recent_store import RecentStorageApi


class RecentEventHandler:
    def __init__(self, recent_storage: RecentStorageApi, *, max_count: int = 10, max_chars: int = 4000) -> None:
        self.recent_storage = recent_storage
        self.max_count = max_count
        self.max_chars = max_chars

    def session_write(self, payload: dict[str, Any], trace_id: str, event_id: str | None = None) -> bool:
        user_text = self._extract_user_text(payload)
        agent_text = self._extract_agent_text(payload)
        record = build_session_record(
            user_text,
            agent_text,
            trace_id,
            {
                "user_id": payload.get("user_id", "01"),
                "channel_id": payload.get("channel_id", "cli"),
                "session_id": payload.get("session_id", "default"),
                "source_event_id": event_id,
            },
        )
        self.recent_storage.append_session(record)
        return should_compress_session(self.recent_storage.read_session(), self.max_count, self.max_chars)

    def recent_compress(self, payload: dict[str, Any]) -> dict | None:
        records = self.recent_storage.read_session()
        max_items = int(payload.get("max_items") or 5)
        compressed, remaining = compress_session_records(records, max_items=max_items)
        if compressed is None:
            return None
        self.recent_storage.replace_session(remaining)
        self.recent_storage.append_recent(compressed)
        self.recent_storage.append_daily(compressed)
        return compressed

    def _extract_user_text(self, payload: dict[str, Any]) -> str:
        message = payload.get("user_message")
        if isinstance(message, dict):
            content = message.get("content") or {}
            if isinstance(content, dict):
                return str(content.get("text") or "")
        dialogue = payload.get("dialogue")
        if isinstance(dialogue, dict):
            return str(dialogue.get("user") or "")
        return str(payload.get("user") or "")

    def _extract_agent_text(self, payload: dict[str, Any]) -> str:
        response = payload.get("agent_response")
        if isinstance(response, dict):
            return str(response.get("final_text") or "")
        dialogue = payload.get("dialogue")
        if isinstance(dialogue, dict):
            return str(dialogue.get("agent") or "")
        return str(payload.get("agent") or "")
