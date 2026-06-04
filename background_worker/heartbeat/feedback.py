from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from storage_client.file_store import FileStore


class HeartbeatFeedbackRecorder:
    def __init__(self, *, store: FileStore | None = None, path: str | Path = ".storage/heartbeat/feedback.jsonl") -> None:
        self.store = store or FileStore()
        self.path = str(path)

    def record(self, payload: dict, trace_id: str) -> dict:
        record = {
            "id": payload.get("id") or f"heartbeat_feedback_{uuid4().hex}",
            "trace_id": payload.get("trace_id") or trace_id,
            "feedback": payload.get("feedback") or payload.get("status") or "unknown",
            "user_id": payload.get("user_id", "01"),
            "reason": payload.get("reason") or {},
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        self.store.append_jsonl(self.path, record)
        return record
