from __future__ import annotations

from dataclasses import asdict, is_dataclass
from typing import Any

from contracts.task import TaskRequest, TaskResult


def build_task_log_payload(
    task: TaskRequest,
    result: TaskResult,
    *,
    tool_calls: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "event_type": "task_log_write",
        "trace_id": task.trace_id,
        "task_id": task.task_id,
        "user_id": task.user_id,
        "channel_id": task.channel_id,
        "goal": task.goal,
        "status": result.status,
        "result_text": result.result_text,
        "tools_allowed": list(task.tools_allowed),
        "tool_calls": tool_calls if tool_calls is not None else result.data.get("tool_calls", []),
        "error": result.error,
        "created_at": result.created_at,
        "task": _plain(task),
        "result": _plain(result),
    }


def _plain(value: Any) -> Any:
    if is_dataclass(value):
        return asdict(value)
    if isinstance(value, dict):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_plain(item) for item in value]
    if isinstance(value, tuple):
        return [_plain(item) for item in value]
    return value
