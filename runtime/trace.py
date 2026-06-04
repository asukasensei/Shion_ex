from __future__ import annotations

from datetime import datetime, timezone
from time import perf_counter
from typing import Any


class TraceLogger:
    def __init__(self, *, echo: bool = False) -> None:
        self.echo = echo
        self.records: list[dict[str, Any]] = []
        self._active: dict[tuple[str, str], float] = {}

    def start_span(self, trace_id: str, name: str) -> None:
        self._active[(trace_id, name)] = perf_counter()
        self._record(trace_id, name, "span_start", {})

    def end_span(self, trace_id: str, name: str, meta: dict[str, Any] | None = None) -> None:
        started_at = self._active.pop((trace_id, name), None)
        duration_ms = None
        if started_at is not None:
            duration_ms = round((perf_counter() - started_at) * 1000, 3)
        payload = {"duration_ms": duration_ms}
        if meta:
            payload.update(meta)
        self._record(trace_id, name, "span_end", payload)

    def log_error(self, trace_id: str, error: Exception, meta: dict[str, Any] | None = None) -> None:
        payload = {
            "error_type": error.__class__.__name__,
            "error": str(error),
        }
        if meta:
            payload.update(meta)
        self._record(trace_id, "error", "error", payload)

    def _record(self, trace_id: str, name: str, event: str, meta: dict[str, Any]) -> None:
        record = {
            "trace_id": trace_id,
            "name": name,
            "event": event,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "meta": meta,
        }
        self.records.append(record)
        if self.echo:
            print(record)
