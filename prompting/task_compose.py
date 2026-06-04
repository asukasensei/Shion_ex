from __future__ import annotations

from dataclasses import asdict, is_dataclass
from typing import Any

from contracts.state import MessageState
from contracts.task import TaskRequest, task_request_to_dict


TASK_RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["steps"],
    "properties": {
        "steps": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["tool", "args"],
                "properties": {
                    "tool": {"type": "string"},
                    "args": {"type": "object"},
                },
            },
        },
        "final_text": {"type": "string"},
    },
}


class TaskPromptComposer:
    def compose(self, task: TaskRequest, state: MessageState | None = None) -> dict[str, Any]:
        context: dict[str, Any] = {}
        if state is not None:
            context = {
                "current_user_message": _current_text(state),
                "time_now": getattr(state, "time_now", ""),
                "intent": _as_plain_data(getattr(state, "intent", None)),
                "related_memory_limited": _as_plain_data(getattr(state, "related_memory", [])[:4]),
            }

        return {
            "system": (
                "You are Shion's task subagent planner. "
                "Create a compact execution plan using only the explicitly allowed tools. "
                "Do not invent unavailable tools. Return only parseable JSON."
            ),
            "task": {
                "goal": task.goal,
                "tools_allowed": list(task.tools_allowed),
                "timeout_s": task.timeout_s,
                "input": dict(task.input),
            },
            "messages": [
                {
                    "role": "user",
                    "content": {
                        "goal": task.goal,
                        "allowed_tools": list(task.tools_allowed),
                        "timeout_s": task.timeout_s,
                        "input": dict(task.input),
                        "context": context,
                    },
                }
            ],
            "response_schema": TASK_RESPONSE_SCHEMA,
            "result_format": {
                "steps": [{"tool": "tool_name", "args": {"key": "value"}}],
                "final_text": "short user-facing result summary",
            },
            "meta": {
                "trace_id": task.trace_id,
                "task_id": task.task_id,
                "composer": "TaskPromptComposer",
                "task_request": task_request_to_dict(task),
            },
        }


def _current_text(state: MessageState) -> str:
    message = getattr(state, "current_message", None)
    content = getattr(message, "content", None)
    text = getattr(content, "text", "")
    return text if isinstance(text, str) else ""


def _as_plain_data(value: Any) -> Any:
    if is_dataclass(value):
        return asdict(value)
    if isinstance(value, dict):
        return {str(key): _as_plain_data(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_as_plain_data(item) for item in value]
    if isinstance(value, tuple):
        return [_as_plain_data(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)
