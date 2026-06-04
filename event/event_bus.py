from __future__ import annotations

from collections import deque
from threading import Lock
from typing import Any

from contracts.errors import QueueStateError, ValidationError
from contracts.event import Event, mark_done, mark_failed, mark_running, validate_event


class EventBus:
    _priority_order = ("immediate", "normal", "batch")

    def __init__(self) -> None:
        self._queues: dict[str, deque[Event]] = {priority: deque() for priority in self._priority_order}
        self._running: dict[str, Event] = {}
        self._done: dict[str, Event] = {}
        self._failed: dict[str, Event] = {}
        self._lock = Lock()

    def push(self, event: Event) -> None:
        validate_event(event)
        if event.status != "pending":
            raise ValidationError("only pending events can be pushed")
        with self._lock:
            self._queues[event.priority].append(event)

    def pop(self, priority: str | None = None) -> Event | None:
        with self._lock:
            if priority is not None:
                self._validate_priority(priority)
                return self._pop_from_priority(priority)
            for candidate in self._priority_order:
                event = self._pop_from_priority(candidate)
                if event is not None:
                    return event
            return None

    def ack(self, event_id: str) -> None:
        with self._lock:
            event = self._running.pop(event_id, None)
            if event is None:
                raise QueueStateError(f"event is not running: {event_id}")
            self._done[event_id] = mark_done(event)

    def fail(self, event_id: str, error: dict[str, Any]) -> None:
        if not isinstance(error, dict):
            raise ValidationError("error must be a dict")
        with self._lock:
            event = self._running.pop(event_id, None)
            if event is None:
                raise QueueStateError(f"event is not running: {event_id}")
            event.payload.setdefault("_errors", []).append(error)
            if event.retry < event.max_retry:
                event.retry += 1
                event.status = "pending"
                self._queues[event.priority].append(event)
                return
            self._failed[event_id] = mark_failed(event, error)

    def size(self) -> int:
        with self._lock:
            return sum(len(queue) for queue in self._queues.values())

    def _pop_from_priority(self, priority: str) -> Event | None:
        queue = self._queues[priority]
        if not queue:
            return None
        event = mark_running(queue.popleft())
        self._running[event.event_id] = event
        return event

    def _validate_priority(self, priority: str) -> None:
        if priority not in self._queues:
            raise ValidationError(f"unknown event priority: {priority}")
