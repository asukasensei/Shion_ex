from __future__ import annotations

import threading
import time
from datetime import datetime, timezone
from typing import Any

from background_worker.handle_event import EventHandler
from background_worker.heartbeat.heartbeat import Heartbeat
from background_worker.heartbeat.should_trigger_heartbeat import HeartbeatTrigger
from background_worker.summary.daily import DailySummaryApi
from contracts.event import Event
from diary.diary import DiaryApi
from event.event_bus import EventBus
from favorability.favorability import FavorabilityApi
from memory.api_layer import MemoryApi
from memory.recent_storage.recent_store import RecentStorageApi
from message.message_bus import MessageBus
from storage_client.file_store import FileStore


class BackgroundWorker:
    def __init__(
        self,
        context: object | None = None,
        *,
        event_bus: EventBus | None = None,
        message_bus: MessageBus | None = None,
        recent_storage: RecentStorageApi | None = None,
        memory_api: MemoryApi | None = None,
        diary_api: DiaryApi | None = None,
        summary_api: DailySummaryApi | None = None,
        favorability_api: FavorabilityApi | None = None,
        store: FileStore | None = None,
        config: object | None = None,
        model_registry: object | None = None,
        poll_interval_s: float = 0.25,
        heartbeat_context: dict[str, Any] | None = None,
    ) -> None:
        self.context = context
        self.event_bus = event_bus or getattr(context, "event_bus", None) or EventBus()
        self.message_bus = message_bus or getattr(context, "message_bus", None) or MessageBus()
        self.config = config or getattr(context, "config", None)
        self.model_registry = model_registry or getattr(context, "model_registry", None)
        self.store = store or FileStore()
        self.recent_storage = recent_storage or RecentStorageApi(store=self.store)
        self.memory_api = memory_api or MemoryApi(store=self.store)
        self.diary_api = diary_api or DiaryApi(store=self.store)
        self.summary_api = summary_api or DailySummaryApi(store=self.store)
        self.favorability_api = favorability_api or FavorabilityApi(store=self.store)
        self.handler = EventHandler(
            event_bus=self.event_bus,
            recent_storage=self.recent_storage,
            memory_api=self.memory_api,
            diary_api=self.diary_api,
            summary_api=self.summary_api,
            favorability_api=self.favorability_api,
            store=self.store,
            config=self.config,
            model_registry=self.model_registry,
        )
        self.poll_interval_s = poll_interval_s
        self.heartbeat_context = heartbeat_context or {}
        self.heartbeat_trigger = HeartbeatTrigger()
        self.heartbeat = Heartbeat()
        self._running = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_scheduled_date: str | None = None
        self.last_error: Exception | None = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._running.set()
        self._thread = threading.Thread(target=self._run_loop, name="shion-background-worker", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running.clear()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None

    def tick(self) -> None:
        consumed = self.consume_event_once()
        if not consumed:
            self.run_scheduled_jobs()

    def consume_event_once(self) -> bool:
        event = self.event_bus.pop()
        if event is None:
            return False
        try:
            self.handler.handle(event)
            self.event_bus.ack(event.event_id)
        except Exception as error:
            self.last_error = error
            try:
                self.event_bus.fail(event.event_id, {"error": error.__class__.__name__, "message": str(error)})
            except Exception:
                pass
        return True

    def run_scheduled_jobs(self) -> None:
        self._maybe_run_daily_jobs()
        self._maybe_trigger_heartbeat()

    def _run_loop(self) -> None:
        while self._running.is_set():
            self.tick()
            time.sleep(self.poll_interval_s)

    def _maybe_run_daily_jobs(self) -> None:
        today = datetime.now(timezone.utc).date().isoformat()
        if self._last_scheduled_date == today:
            return
        self._last_scheduled_date = today
        user_id = str(self.heartbeat_context.get("user_id") or "01")
        records = self.recent_storage.read_daily(today)
        if records and self.diary_api.should_create(user_id, today):
            self.diary_api.create(user_id, today, records)
        if records and self.summary_api.should_create(user_id, today):
            self.summary_api.create(user_id, today, records)

    def _maybe_trigger_heartbeat(self) -> None:
        context = {
            "now": datetime.now(timezone.utc).isoformat(),
            "user_id": "01",
            "channel_id": "cli",
            "session_id": "default",
            **self.heartbeat_context,
        }
        if not self.heartbeat_trigger.should_trigger(context):
            return
        reason = self.heartbeat_trigger.build_reason(context)
        candidate = self.heartbeat.build_candidate(reason)
        message = self.heartbeat.to_message(candidate)
        self.message_bus.push(message)
        self.heartbeat_context["last_heartbeat_at"] = datetime.now(timezone.utc).isoformat()
