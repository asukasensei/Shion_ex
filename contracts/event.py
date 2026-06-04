from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from contracts.errors import ValidationError

EVENT_PRIORITIES = {"immediate", "normal", "batch"}
EVENT_STATUSES = {"pending", "running", "done", "failed"}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex}"


def _require_non_empty_string(value: Any, field_name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{field_name} must be a non-empty string")


@dataclass
class Event:
    event_id: str
    trace_id: str
    source: str
    type: str
    priority: str
    payload: dict[str, Any]
    retry: int
    max_retry: int
    status: str
    created_at: str
    updated_at: str | None = None


def validate_event(event: Event) -> None:
    if not isinstance(event, Event):
        raise ValidationError("event must be an Event")
    _require_non_empty_string(event.event_id, "event_id")
    _require_non_empty_string(event.trace_id, "trace_id")
    _require_non_empty_string(event.source, "source")
    _require_non_empty_string(event.type, "type")
    if event.priority not in EVENT_PRIORITIES:
        raise ValidationError(f"priority must be one of {sorted(EVENT_PRIORITIES)}")
    if not isinstance(event.payload, dict):
        raise ValidationError("payload must be a dict")
    if not isinstance(event.retry, int) or event.retry < 0:
        raise ValidationError("retry must be a non-negative integer")
    if not isinstance(event.max_retry, int) or event.max_retry < 0:
        raise ValidationError("max_retry must be a non-negative integer")
    if event.retry > event.max_retry:
        raise ValidationError("retry cannot exceed max_retry")
    if event.status not in EVENT_STATUSES:
        raise ValidationError(f"status must be one of {sorted(EVENT_STATUSES)}")
    _require_non_empty_string(event.created_at, "created_at")
    if event.updated_at is not None and not isinstance(event.updated_at, str):
        raise ValidationError("updated_at must be a string or None")


def new_event(
    *,
    type: str,
    payload: dict[str, Any],
    trace_id: str,
    source: str = "runtime",
    priority: str = "normal",
    retry: int = 0,
    max_retry: int = 3,
    status: str = "pending",
    event_id: str | None = None,
    created_at: str | None = None,
    updated_at: str | None = None,
) -> Event:
    event = Event(
        event_id=event_id or _new_id("evt"),
        trace_id=trace_id,
        source=source,
        type=type,
        priority=priority,
        payload=payload,
        retry=retry,
        max_retry=max_retry,
        status=status,
        created_at=created_at or _now_iso(),
        updated_at=updated_at,
    )
    validate_event(event)
    return event


def mark_running(event: Event) -> Event:
    validate_event(event)
    event.status = "running"
    event.updated_at = _now_iso()
    validate_event(event)
    return event


def mark_done(event: Event, result: dict[str, Any] | None = None) -> Event:
    validate_event(event)
    event.status = "done"
    event.updated_at = _now_iso()
    if result is not None:
        event.payload["_result"] = result
    validate_event(event)
    return event


def mark_failed(event: Event, error: dict[str, Any]) -> Event:
    validate_event(event)
    if not isinstance(error, dict):
        raise ValidationError("error must be a dict")
    event.status = "failed"
    event.updated_at = _now_iso()
    event.payload["_error"] = error
    validate_event(event)
    return event


def event_to_dict(event: Event) -> dict[str, Any]:
    validate_event(event)
    return asdict(event)
