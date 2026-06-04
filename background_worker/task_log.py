from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from storage_client.file_store import FileStore


class TaskLogWriter:
    def __init__(self, *, store: FileStore | None = None, path: str | Path = ".storage/task/task.json") -> None:
        self.store = store or FileStore()
        self.path = str(path)

    def record(self, payload: dict[str, Any], *, trace_id: str, event_id: str | None = None) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise TypeError("task log payload must be a dict")
        record = self._normalize(payload, trace_id=trace_id, event_id=event_id)
        with self.store.acquire_lock(self.path):
            raw = self.store.read_json(self.path, default=[])
            records = raw if isinstance(raw, list) else []
            if not self._contains(records, record):
                records.append(record)
                self.store.atomic_write_json(self.path, records)
        return record

    def _normalize(self, payload: dict[str, Any], *, trace_id: str, event_id: str | None) -> dict[str, Any]:
        task = payload.get("task") if isinstance(payload.get("task"), dict) else {}
        result = payload.get("result") if isinstance(payload.get("result"), dict) else {}
        task_result = payload.get("task_result") if isinstance(payload.get("task_result"), dict) else {}
        data = task_result.get("data") if isinstance(task_result.get("data"), dict) else {}
        tool_calls = payload.get("tool_calls") or result.get("tool_calls") or data.get("tool_calls") or []
        if not isinstance(tool_calls, list):
            tool_calls = [tool_calls]
        task_id = (
            payload.get("task_id")
            or task.get("task_id")
            or result.get("task_id")
            or task_result.get("task_id")
            or "unknown"
        )
        status = payload.get("status") or result.get("status") or task_result.get("status") or "unknown"
        record_id = payload.get("id") or (f"tasklog_{event_id}" if event_id else f"tasklog_{uuid4().hex}")
        return {
            "id": str(record_id),
            "event_id": event_id,
            "trace_id": str(payload.get("trace_id") or trace_id),
            "task_id": str(task_id),
            "status": str(status),
            "tool_calls": tool_calls,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "meta": {
                "source": payload.get("source"),
                "error": payload.get("error") or result.get("error") or task_result.get("error"),
            },
        }

    def _contains(self, records: list[dict], record: dict[str, Any]) -> bool:
        for existing in records:
            if existing.get("id") == record.get("id"):
                return True
            if record.get("event_id") and existing.get("event_id") == record.get("event_id"):
                return True
            same_task_state = (
                existing.get("trace_id") == record.get("trace_id")
                and existing.get("task_id") == record.get("task_id")
                and existing.get("status") == record.get("status")
                and existing.get("tool_calls") == record.get("tool_calls")
            )
            if same_task_state:
                return True
        return False
