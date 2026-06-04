from __future__ import annotations

import inspect
import time
from typing import Any


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Any] = {}

    def register(self, name: str, tool: object) -> None:
        normalized = _normalize_name(name)
        if not normalized:
            raise ValueError("tool name must be a non-empty string")
        self._tools[normalized] = tool

    def list_tools(self) -> list[dict]:
        items: list[dict[str, Any]] = []
        for name, tool in sorted(self._tools.items()):
            items.append(
                {
                    "name": name,
                    "description": str(getattr(tool, "description", "") or ""),
                    "high_risk": bool(getattr(tool, "high_risk", False)),
                    "actions": list(getattr(tool, "actions", []) or []),
                }
            )
        return items

    def get(self, name: str) -> object | None:
        return self._tools.get(_normalize_name(name))

    def call_tool(self, name: str, args: dict) -> dict:
        started = time.perf_counter()
        normalized = _normalize_name(name)
        task_id = ""
        try:
            if args is None:
                call_args: dict[str, Any] = {}
            elif isinstance(args, dict):
                call_args = dict(args)
            else:
                return _result(
                    False,
                    {},
                    {
                        "type": "invalid_tool_args",
                        "message": "tool args must be a dict",
                        "tool_name": normalized,
                    },
                    started,
                    task_id,
                )
            task_id = str(call_args.get("task_id") or call_args.get("_task_id") or "")
            tool = self.get(normalized)
            if tool is None:
                return _result(
                    False,
                    {},
                    {"type": "tool_not_found", "message": f"tool not found: {normalized}", "tool_name": normalized},
                    started,
                    task_id,
                )
            permission_error = _permission_error(tool, call_args)
            if permission_error is not None:
                return _result(False, {}, permission_error, started, task_id)
            raw = _invoke_tool(tool, call_args)
            normalized_result = _normalize_tool_result(raw)
            return _result(
                bool(normalized_result["success"]),
                normalized_result["data"],
                normalized_result["error"],
                started,
                task_id,
                normalized_result.get("meta"),
            )
        except Exception as error:
            return _result(
                False,
                {},
                {"type": type(error).__name__, "message": str(error), "tool_name": normalized},
                started,
                task_id,
            )


def _invoke_tool(tool: Any, args: dict[str, Any]) -> Any:
    action = args.get("action")
    if isinstance(action, str) and action and hasattr(tool, action):
        method = getattr(tool, action)
        if callable(method):
            action_args = {key: value for key, value in args.items() if key not in {"action", "task_id", "_task_id"}}
            return _call_with_args(method, action_args)

    for attr in ("run", "call"):
        method = getattr(tool, attr, None)
        if callable(method):
            return _call_with_args(method, args)
    if callable(tool):
        return _call_with_args(tool, args)
    raise TypeError("tool is not callable and has no run/call/action method")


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
    filtered = {
        key: value
        for key, value in args.items()
        if key in parameters and key not in {"task_id", "_task_id"}
    }
    return func(**filtered)


def _permission_error(tool: Any, args: dict[str, Any]) -> dict[str, Any] | None:
    checker = getattr(tool, "is_allowed", None) or getattr(tool, "requires_permission", None)
    if not callable(checker):
        return None
    allowed = checker(args)
    if allowed is True or allowed is None:
        return None
    if isinstance(allowed, dict):
        return {
            "type": str(allowed.get("type") or "permission_denied"),
            "message": str(allowed.get("message") or "tool call denied by permission policy"),
            "tool_name": str(getattr(tool, "name", "")),
        }
    return {
        "type": "permission_denied",
        "message": "tool call denied by permission policy",
        "tool_name": str(getattr(tool, "name", "")),
    }


def _normalize_tool_result(result: Any) -> dict[str, Any]:
    if isinstance(result, dict) and "success" in result:
        return {
            "success": bool(result.get("success")),
            "data": result.get("data") if isinstance(result.get("data"), dict) else {},
            "error": result.get("error"),
            "meta": result.get("meta") if isinstance(result.get("meta"), dict) else {},
        }
    if isinstance(result, dict):
        return {"success": True, "data": result, "error": None, "meta": {}}
    return {"success": True, "data": {"value": result}, "error": None, "meta": {}}


def _result(
    success: bool,
    data: dict[str, Any],
    error: Any,
    started: float,
    task_id: str,
    extra_meta: dict[str, Any] | None = None,
) -> dict:
    meta = dict(extra_meta or {})
    meta["elapsed_ms"] = int((time.perf_counter() - started) * 1000)
    meta["task_id"] = task_id
    return {
        "success": success,
        "data": data,
        "error": error,
        "meta": meta,
    }


def _normalize_name(name: str) -> str:
    return str(name or "").strip().lower()
