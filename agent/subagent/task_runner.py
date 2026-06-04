from __future__ import annotations

import inspect
import json
import time
from typing import Any

from contracts.task import TaskRequest, TaskResult, new_task_result, validate_task_request


class TaskRunner:
    def __init__(self, tool_registry: Any | None = None) -> None:
        self.tool_registry = tool_registry

    def run(self, task: TaskRequest, plan: dict[str, Any]) -> TaskResult:
        try:
            validate_task_request(task)
            normalized_plan = _normalize_plan(plan)
            steps = normalized_plan.get("steps", [])
            tool_calls: list[dict[str, Any]] = []

            for step in steps:
                tool_name = _tool_name(step)
                args = step.get("args") if isinstance(step.get("args"), dict) else {}
                if not tool_name:
                    return self._failed(task, "invalid_plan", "tool step is missing tool name", tool_calls)
                if tool_name not in task.tools_allowed:
                    return self._failed(
                        task,
                        "tool_not_allowed",
                        f"tool is not allowed for this task: {tool_name}",
                        tool_calls,
                    )

                started = time.perf_counter()
                result = self.call_tool(tool_name, args)
                duration_ms = int((time.perf_counter() - started) * 1000)
                record = {
                    "tool_name": tool_name,
                    "args": args,
                    "result": result,
                    "duration_ms": duration_ms,
                    "success": bool(result.get("success")),
                }
                tool_calls.append(record)
                if not result.get("success"):
                    message = _error_message(result.get("error")) or f"tool failed: {tool_name}"
                    return self._failed(task, "tool_failed", message, tool_calls)

            result_text = _result_text(task, normalized_plan, tool_calls)
            return new_task_result(
                task_id=task.task_id,
                trace_id=task.trace_id,
                status="success",
                result_text=result_text,
                data={
                    "user_id": task.user_id,
                    "channel_id": task.channel_id,
                    "parent_message_id": task.parent_message_id,
                    "goal": task.goal,
                    "plan": normalized_plan,
                    "tool_calls": tool_calls,
                },
            )
        except Exception as error:
            return new_task_result(
                task_id=getattr(task, "task_id", "task_unknown"),
                trace_id=getattr(task, "trace_id", "trace_unknown"),
                status="failed",
                result_text="任务执行失败了。",
                data={
                    "user_id": getattr(task, "user_id", "01"),
                    "channel_id": getattr(task, "channel_id", "cli"),
                    "parent_message_id": getattr(task, "parent_message_id", ""),
                },
                error={"type": type(error).__name__, "message": str(error)},
            )

    def call_tool(self, tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
        if self.tool_registry is None:
            return _tool_error(tool_name, "missing_tool_registry", "no ToolRegistry is configured")

        try:
            if hasattr(self.tool_registry, "call_tool"):
                return _normalize_tool_result(self.tool_registry.call_tool(tool_name, args))

            tool = None
            if hasattr(self.tool_registry, "get"):
                tool = self.tool_registry.get(tool_name)
            if tool is None:
                return _tool_error(tool_name, "tool_not_found", f"tool not found: {tool_name}")

            return _normalize_tool_result(_invoke_tool(tool, args))
        except Exception as error:
            return _tool_error(tool_name, type(error).__name__, str(error))

    def _failed(
        self,
        task: TaskRequest,
        error_type: str,
        message: str,
        tool_calls: list[dict[str, Any]],
    ) -> TaskResult:
        return new_task_result(
            task_id=task.task_id,
            trace_id=task.trace_id,
            status="failed",
            result_text=message,
            data={
                "user_id": task.user_id,
                "channel_id": task.channel_id,
                "parent_message_id": task.parent_message_id,
                "goal": task.goal,
                "tool_calls": tool_calls,
            },
            error={"type": error_type, "message": message},
        )


def _normalize_plan(plan: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(plan, dict):
        return {"steps": [], "final_text": ""}
    normalized = dict(plan)
    steps = normalized.get("steps")
    if isinstance(steps, list):
        normalized["steps"] = [step for step in steps if isinstance(step, dict)]
    elif "tool" in normalized or "tool_name" in normalized:
        normalized["steps"] = [
            {
                "tool": normalized.get("tool") or normalized.get("tool_name"),
                "args": normalized.get("args") if isinstance(normalized.get("args"), dict) else {},
            }
        ]
    else:
        normalized["steps"] = []
    return normalized


def _tool_name(step: dict[str, Any]) -> str:
    return str(step.get("tool") or step.get("tool_name") or step.get("name") or "").strip()


def _invoke_tool(tool: Any, args: dict[str, Any]) -> Any:
    for attr in ("run", "call"):
        method = getattr(tool, attr, None)
        if callable(method):
            return _call_with_args(method, args)
    if callable(tool):
        return _call_with_args(tool, args)
    raise TypeError("tool is not callable and has no run/call method")


def _call_with_args(func: Any, args: dict[str, Any]) -> Any:
    try:
        signature = inspect.signature(func)
    except (TypeError, ValueError):
        return func(**args)
    parameters = signature.parameters
    if any(param.kind == inspect.Parameter.VAR_KEYWORD for param in parameters.values()):
        return func(**args)
    if len(parameters) == 1:
        only = next(iter(parameters.values()))
        if only.name == "args" or only.name not in args:
            return func(args)
    return func(**{key: value for key, value in args.items() if key in parameters})


def _normalize_tool_result(result: Any) -> dict[str, Any]:
    if isinstance(result, dict):
        if "success" in result:
            return {
                "success": bool(result.get("success")),
                "data": result.get("data") if isinstance(result.get("data"), dict) else {},
                "error": result.get("error"),
            }
        return {"success": True, "data": result, "error": None}
    return {"success": True, "data": {"value": result}, "error": None}


def _tool_error(tool_name: str, error_type: str, message: str) -> dict[str, Any]:
    return {
        "success": False,
        "data": {},
        "error": {"type": error_type, "message": message, "tool_name": tool_name},
    }


def _error_message(error: Any) -> str:
    if isinstance(error, dict):
        return str(error.get("message") or error.get("error") or "")
    return str(error or "")


def _result_text(task: TaskRequest, plan: dict[str, Any], tool_calls: list[dict[str, Any]]) -> str:
    final_text = plan.get("final_text")
    if isinstance(final_text, str) and final_text.strip():
        return final_text.strip()
    if not tool_calls:
        return "任务已完成。"

    data = tool_calls[-1].get("result", {}).get("data", {})
    for key in ("result_text", "text", "output", "result", "value"):
        value = data.get(key) if isinstance(data, dict) else None
        if isinstance(value, str) and value.strip():
            return value.strip()
    if isinstance(data, dict) and data:
        return json.dumps(data, ensure_ascii=False)
    return f"任务已完成：{task.goal}"
