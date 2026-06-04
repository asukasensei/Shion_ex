from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from contracts.errors import ValidationError
from contracts.task import TaskRequest, task_request_to_dict, validate_task_request


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex}"


def _require_non_empty_string(value: Any, field_name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{field_name} must be a non-empty string")


@dataclass
class AgentResponse:
    trace_id: str
    message_id: str
    final_text: str
    is_task: bool
    task_request: TaskRequest | None
    emotion_hint: dict[str, Any] = field(default_factory=dict)
    reply_intent: str = ""
    memory_hints: list[dict[str, Any]] = field(default_factory=list)
    raw_model_output: dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=_now_iso)


def validate_agent_response(response: AgentResponse) -> None:
    if not isinstance(response, AgentResponse):
        raise ValidationError("response must be an AgentResponse")
    _require_non_empty_string(response.trace_id, "trace_id")
    _require_non_empty_string(response.message_id, "message_id")
    if not isinstance(response.final_text, str):
        raise ValidationError("final_text must be a string")
    if not isinstance(response.is_task, bool):
        raise ValidationError("is_task must be a bool")
    if response.task_request is not None:
        validate_task_request(response.task_request)
    if not isinstance(response.emotion_hint, dict):
        raise ValidationError("emotion_hint must be a dict")
    if not isinstance(response.reply_intent, str):
        raise ValidationError("reply_intent must be a string")
    if not isinstance(response.memory_hints, list):
        raise ValidationError("memory_hints must be a list")
    if not isinstance(response.raw_model_output, dict):
        raise ValidationError("raw_model_output must be a dict")
    _require_non_empty_string(response.created_at, "created_at")


def new_agent_response(
    *,
    trace_id: str,
    final_text: str,
    is_task: bool = False,
    task_request: TaskRequest | None = None,
    message_id: str | None = None,
    emotion_hint: dict[str, Any] | None = None,
    reply_intent: str = "",
    memory_hints: list[dict[str, Any]] | None = None,
    raw_model_output: dict[str, Any] | None = None,
    created_at: str | None = None,
) -> AgentResponse:
    response = AgentResponse(
        trace_id=trace_id,
        message_id=message_id or _new_id("resp"),
        final_text=final_text,
        is_task=is_task,
        task_request=task_request,
        emotion_hint=emotion_hint or {},
        reply_intent=reply_intent,
        memory_hints=memory_hints or [],
        raw_model_output=raw_model_output or {},
        created_at=created_at or _now_iso(),
    )
    validate_agent_response(response)
    return response


def response_to_dict(response: AgentResponse) -> dict[str, Any]:
    validate_agent_response(response)
    data = asdict(response)
    if response.task_request is not None:
        data["task_request"] = task_request_to_dict(response.task_request)
    return data
