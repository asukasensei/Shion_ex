from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from contracts.errors import ValidationError

TASK_RETURN_POLICIES = {"message_bus", "event_only"}
TASK_RESULT_STATUSES = {"success", "failed", "timeout", "cancelled"}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex}"


def _require_non_empty_string(value: Any, field_name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{field_name} must be a non-empty string")


@dataclass
class TaskRequest:
    task_id: str
    trace_id: str
    parent_message_id: str
    user_id: str
    channel_id: str
    goal: str
    input: dict[str, Any]
    tools_allowed: list[str]
    timeout_s: int
    return_policy: str
    created_at: str


@dataclass
class TaskResult:
    task_id: str
    trace_id: str
    status: str
    result_text: str
    data: dict[str, Any] = field(default_factory=dict)
    error: dict[str, Any] | None = None
    created_at: str = field(default_factory=_now_iso)


def validate_task_request(task: TaskRequest) -> None:
    if not isinstance(task, TaskRequest):
        raise ValidationError("task must be a TaskRequest")
    _require_non_empty_string(task.task_id, "task_id")
    _require_non_empty_string(task.trace_id, "trace_id")
    _require_non_empty_string(task.parent_message_id, "parent_message_id")
    _require_non_empty_string(task.user_id, "user_id")
    _require_non_empty_string(task.channel_id, "channel_id")
    _require_non_empty_string(task.goal, "goal")
    if not isinstance(task.input, dict):
        raise ValidationError("input must be a dict")
    if not isinstance(task.tools_allowed, list) or not all(isinstance(item, str) for item in task.tools_allowed):
        raise ValidationError("tools_allowed must be a list of strings")
    if not isinstance(task.timeout_s, int) or task.timeout_s <= 0:
        raise ValidationError("timeout_s is required and must be a positive integer")
    if task.return_policy not in TASK_RETURN_POLICIES:
        raise ValidationError(f"return_policy must be one of {sorted(TASK_RETURN_POLICIES)}")
    _require_non_empty_string(task.created_at, "created_at")


def validate_task_result(result: TaskResult) -> None:
    if not isinstance(result, TaskResult):
        raise ValidationError("result must be a TaskResult")
    _require_non_empty_string(result.task_id, "task_id")
    _require_non_empty_string(result.trace_id, "trace_id")
    if result.status not in TASK_RESULT_STATUSES:
        raise ValidationError(f"status must be one of {sorted(TASK_RESULT_STATUSES)}")
    if not isinstance(result.result_text, str):
        raise ValidationError("result_text must be a string")
    if not isinstance(result.data, dict):
        raise ValidationError("data must be a dict")
    if result.error is not None and not isinstance(result.error, dict):
        raise ValidationError("error must be a dict or None")
    _require_non_empty_string(result.created_at, "created_at")


def new_task_request(
    *,
    trace_id: str,
    parent_message_id: str,
    user_id: str,
    channel_id: str,
    goal: str,
    input: dict[str, Any] | None = None,
    tools_allowed: list[str] | None = None,
    timeout_s: int,
    return_policy: str = "message_bus",
    task_id: str | None = None,
    created_at: str | None = None,
) -> TaskRequest:
    task = TaskRequest(
        task_id=task_id or _new_id("task"),
        trace_id=trace_id,
        parent_message_id=parent_message_id,
        user_id=user_id,
        channel_id=channel_id,
        goal=goal,
        input=input or {},
        tools_allowed=tools_allowed or [],
        timeout_s=timeout_s,
        return_policy=return_policy,
        created_at=created_at or _now_iso(),
    )
    validate_task_request(task)
    return task


def new_task_result(
    *,
    task_id: str,
    trace_id: str,
    status: str,
    result_text: str,
    data: dict[str, Any] | None = None,
    error: dict[str, Any] | None = None,
    created_at: str | None = None,
) -> TaskResult:
    result = TaskResult(
        task_id=task_id,
        trace_id=trace_id,
        status=status,
        result_text=result_text,
        data=data or {},
        error=error,
        created_at=created_at or _now_iso(),
    )
    validate_task_result(result)
    return result


def task_request_to_dict(task: TaskRequest) -> dict[str, Any]:
    validate_task_request(task)
    return asdict(task)


def task_request_from_dict(data: dict[str, Any]) -> TaskRequest:
    if not isinstance(data, dict):
        raise ValidationError("task request data must be a dict")
    task = TaskRequest(
        task_id=data.get("task_id", ""),
        trace_id=data.get("trace_id", ""),
        parent_message_id=data.get("parent_message_id", ""),
        user_id=data.get("user_id", ""),
        channel_id=data.get("channel_id", ""),
        goal=data.get("goal", ""),
        input=data.get("input") or {},
        tools_allowed=data.get("tools_allowed") or [],
        timeout_s=data.get("timeout_s"),
        return_policy=data.get("return_policy", ""),
        created_at=data.get("created_at", ""),
    )
    validate_task_request(task)
    return task


def task_result_to_dict(result: TaskResult) -> dict[str, Any]:
    validate_task_result(result)
    return asdict(result)


def task_result_from_dict(data: dict[str, Any]) -> TaskResult:
    if not isinstance(data, dict):
        raise ValidationError("task result data must be a dict")
    result = TaskResult(
        task_id=data.get("task_id", ""),
        trace_id=data.get("trace_id", ""),
        status=data.get("status", ""),
        result_text=data.get("result_text", ""),
        data=data.get("data") or {},
        error=data.get("error"),
        created_at=data.get("created_at", ""),
    )
    validate_task_result(result)
    return result


def task_result_to_message(result: TaskResult):
    validate_task_result(result)
    from contracts.message import new_message

    return new_message(
        source="subagent",
        target="agent",
        type="task_result",
        content=result.result_text or result.status,
        user_id=result.data.get("user_id", "01"),
        channel_id=result.data.get("channel_id", "cli"),
        session_id=result.data.get("session_id", "default"),
        trace_id=result.trace_id,
        parent_id=result.data.get("parent_message_id"),
        meta={
            "task_id": result.task_id,
            "task_result": task_result_to_dict(result),
        },
    )
