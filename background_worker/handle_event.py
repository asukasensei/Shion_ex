from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from contracts.event import Event, new_event, validate_event
from background_worker.heartbeat.feedback import HeartbeatFeedbackRecorder
from background_worker.memory_handle.handle_database_memory import maintain_memories
from background_worker.memory_handle.handle_memory import MemoryEventHandler
from background_worker.memory_handle.handle_recent import RecentEventHandler
from background_worker.summary.daily import DailySummaryApi
from background_worker.task_log import TaskLogWriter
from diary.diary import DiaryApi
from favorability.favorability import FavorabilityApi
from memory.api_layer import MemoryApi
from memory.recent_storage.recent_store import RecentStorageApi
from storage_client.file_store import FileStore


class EventHandler:
    def __init__(
        self,
        *,
        event_bus: object | None = None,
        recent_storage: RecentStorageApi | None = None,
        memory_api: MemoryApi | None = None,
        diary_api: DiaryApi | None = None,
        summary_api: DailySummaryApi | None = None,
        favorability_api: FavorabilityApi | None = None,
        feedback_recorder: HeartbeatFeedbackRecorder | None = None,
        task_log_writer: TaskLogWriter | None = None,
        store: FileStore | None = None,
        config: object | None = None,
        model_registry: object | None = None,
    ) -> None:
        self.event_bus = event_bus
        self.store = store or FileStore()
        self.config = config
        self.model_registry = model_registry
        self.recent_storage = recent_storage or RecentStorageApi(store=self.store)
        self.memory_api = memory_api or MemoryApi(store=self.store)
        self.diary_api = diary_api or DiaryApi(store=self.store, model_registry=self.model_registry)
        self.summary_api = summary_api or DailySummaryApi(store=self.store, model_registry=self.model_registry)
        self.favorability_api = favorability_api or FavorabilityApi(store=self.store)
        self.feedback_recorder = feedback_recorder or HeartbeatFeedbackRecorder(store=self.store)
        self.task_log_writer = task_log_writer or TaskLogWriter(store=self.store)
        self.recent_handler = RecentEventHandler(
            self.recent_storage,
            max_count=self._config_int("recent_max_count", 10),
            max_chars=self._config_int("recent_max_chars", 4000),
        )
        self.memory_handler = MemoryEventHandler(self.memory_api, model_registry=self.model_registry)

    def handle(self, event: Event) -> dict[str, Any]:
        validate_event(event)
        handlers = {
            "session_write": self._handle_session_write,
            "recent_compress": self._handle_recent_compress,
            "memory_extract": self._handle_memory_extract,
            "memory_write": self._handle_memory_write,
            "memory_maintenance": self._handle_memory_maintenance,
            "task_log_write": self._handle_task_log_write,
            "diary_write": self._handle_diary_write,
            "summary_daily": self._handle_summary_daily,
            "favorability_update": self._handle_favorability_update,
            "heartbeat_feedback": self._handle_heartbeat_feedback,
        }
        handler = handlers.get(event.type)
        if handler is None:
            return {"handled": False, "event_type": event.type}
        result = handler(event)
        result.setdefault("handled", True)
        result.setdefault("event_type", event.type)
        return result

    def _handle_session_write(self, event: Event) -> dict[str, Any]:
        should_compress = self.recent_handler.session_write(event.payload, event.trace_id, event.event_id)
        if should_compress and self.event_bus is not None:
            self.event_bus.push(
                new_event(
                    type="recent_compress",
                    payload={"trigger_event_id": event.event_id},
                    trace_id=event.trace_id,
                    source="background_worker",
                    priority="normal",
                )
            )
        return {"should_compress": should_compress, "session_count": len(self.recent_storage.read_session())}

    def _handle_recent_compress(self, event: Event) -> dict[str, Any]:
        compressed = self.recent_handler.recent_compress(event.payload)
        return {"compressed": compressed is not None, "record": compressed}

    def _handle_memory_extract(self, event: Event) -> dict[str, Any]:
        ids = self.memory_handler.extract_and_write(event.payload, event.trace_id)
        return {"memory_ids": ids}

    def _handle_memory_write(self, event: Event) -> dict[str, Any]:
        ids = self.memory_handler.write_payload(event.payload)
        return {"memory_ids": ids}

    def _handle_memory_maintenance(self, event: Event) -> dict[str, Any]:
        return maintain_memories(self.memory_api, user_id=event.payload.get("user_id"))

    def _handle_task_log_write(self, event: Event) -> dict[str, Any]:
        record = self.task_log_writer.record(event.payload, trace_id=event.trace_id, event_id=event.event_id)
        return {"record": record}

    def _handle_diary_write(self, event: Event) -> dict[str, Any]:
        user_id = str(event.payload.get("user_id") or "01")
        date = str(event.payload.get("date") or _today())
        text = event.payload.get("text")
        if isinstance(text, str) and text.strip():
            self.diary_api.write(user_id, date, text)
            return {"date": date, "written": True}
        records = event.payload.get("daily_records")
        if not isinstance(records, list):
            records = self.recent_storage.read_daily(date)
        created = self.diary_api.create(user_id, date, records)
        return {"date": date, "written": True, "chars": len(created)}

    def _handle_summary_daily(self, event: Event) -> dict[str, Any]:
        user_id = str(event.payload.get("user_id") or "01")
        date = str(event.payload.get("date") or _today())
        records = event.payload.get("daily_records")
        if not isinstance(records, list):
            records = self.recent_storage.read_daily(date)
        summary = self.summary_api.create(user_id, date, records)
        return {"date": date, "record_count": summary.get("record_count", 0)}

    def _handle_favorability_update(self, event: Event) -> dict[str, Any]:
        user_id = str(event.payload.get("user_id") or "01")
        delta = event.payload.get("delta")
        if not isinstance(delta, dict):
            delta = self.favorability_api.calculate_delta(
                event.payload.get("dialogue") or {},
                event.payload.get("emotion_hint") or {},
            )
        state = self.favorability_api.update(
            user_id,
            delta,
            {
                "trace_id": event.trace_id,
                "event_id": event.event_id,
                "source": event.source,
                "payload": {
                    "reply_intent": event.payload.get("reply_intent"),
                    "channel_id": event.payload.get("channel_id"),
                    "session_id": event.payload.get("session_id"),
                },
            },
        )
        return {"state": state, "delta": delta}

    def _handle_heartbeat_feedback(self, event: Event) -> dict[str, Any]:
        record = self.feedback_recorder.record(event.payload, event.trace_id)
        return {"record": record}

    def _config_int(self, key: str, default: int) -> int:
        if self.config is None:
            return default
        for method_name in ("get_background", "get_storage", "load"):
            method = getattr(self.config, method_name, None)
            if method is None:
                continue
            try:
                data = method()
            except TypeError:
                continue
            if isinstance(data, dict) and key in data:
                try:
                    return int(data[key])
                except (TypeError, ValueError):
                    return default
        return default


def _today() -> str:
    return datetime.now(timezone.utc).date().isoformat()
