from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4


def _parse_time(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


class HeartbeatTrigger:
    def should_trigger(self, context: dict) -> bool:
        if context.get("enabled") is False:
            return False
        if context.get("force") is True:
            return True
        now = _parse_time(context.get("now")) or datetime.now(timezone.utc)
        last_active = _parse_time(context.get("last_active_at"))
        last_heartbeat = _parse_time(context.get("last_heartbeat_at"))
        min_idle_minutes = int(context.get("min_idle_minutes") or 30)
        min_interval_minutes = int(context.get("min_interval_minutes") or 120)
        if last_heartbeat and (now - last_heartbeat).total_seconds() < min_interval_minutes * 60:
            return False
        if last_active is None:
            return False
        return (now - last_active).total_seconds() >= min_idle_minutes * 60

    def build_reason(self, context: dict) -> dict:
        return {
            "reason_id": f"heartbeat_{uuid4().hex}",
            "trace_id": context.get("trace_id") or f"trace_{uuid4().hex}",
            "kind": context.get("kind") or "idle_check",
            "user_id": context.get("user_id") or "01",
            "channel_id": context.get("channel_id") or "cli",
            "session_id": context.get("session_id") or "default",
            "context": {key: value for key, value in context.items() if key not in {"memory_api", "message_bus"}},
        }
