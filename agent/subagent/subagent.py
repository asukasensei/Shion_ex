from __future__ import annotations

import json
import queue
import re
import threading
from typing import Any

from contracts.task import TaskRequest, TaskResult, new_task_result, validate_task_request
from prompting.task_compose import TaskPromptComposer, TASK_RESPONSE_SCHEMA
from agent.subagent.task_runner import TaskRunner


class SubAgent:
    def __init__(
        self,
        *,
        runner: TaskRunner | None = None,
        tool_registry: Any | None = None,
        llm_model: Any | None = None,
        prompt_composer: TaskPromptComposer | None = None,
    ) -> None:
        self.runner = runner or TaskRunner(tool_registry)
        self.llm_model = llm_model
        self.prompt_composer = prompt_composer or TaskPromptComposer()

    def handle(self, task: TaskRequest) -> TaskResult:
        try:
            validate_task_request(task)
        except Exception as error:
            return _failed_from_task(task, "invalid_task", str(error))

        result_queue: queue.Queue[TaskResult | Exception] = queue.Queue(maxsize=1)

        def target() -> None:
            try:
                prompt = self.prompt_composer.compose(task)
                plan = self._build_plan(task, prompt)
                result_queue.put(self.runner.run(task, plan))
            except Exception as error:
                result_queue.put(error)

        thread = threading.Thread(target=target, daemon=True)
        thread.start()
        thread.join(task.timeout_s)
        if thread.is_alive():
            return new_task_result(
                task_id=task.task_id,
                trace_id=task.trace_id,
                status="timeout",
                result_text="任务超时了。",
                data={
                    "user_id": task.user_id,
                    "channel_id": task.channel_id,
                    "parent_message_id": task.parent_message_id,
                    "goal": task.goal,
                    "timeout_s": task.timeout_s,
                },
                error={"type": "timeout", "message": f"task exceeded {task.timeout_s}s"},
            )

        item = result_queue.get_nowait()
        if isinstance(item, Exception):
            return _failed_from_task(task, type(item).__name__, str(item))
        return item

    def _build_plan(self, task: TaskRequest, prompt: dict[str, Any]) -> dict[str, Any]:
        explicit_plan = task.input.get("plan")
        if explicit_plan is not None:
            return _parse_plan(explicit_plan)

        tool_name = task.input.get("tool") or task.input.get("tool_name")
        if isinstance(tool_name, str) and tool_name:
            args = task.input.get("args") if isinstance(task.input.get("args"), dict) else {}
            return {"steps": [{"tool": tool_name, "args": args}], "final_text": ""}

        final_text = task.input.get("final_text")
        if isinstance(final_text, str) and final_text.strip():
            return {"steps": [], "final_text": final_text.strip()}

        if self.llm_model is not None:
            raw = _call_llm(self.llm_model, prompt)
            return _parse_plan(raw)

        return {"steps": [], "final_text": task.input.get("final_text") or "任务已完成。"}


def _call_llm(model: Any, prompt: dict[str, Any]) -> Any:
    func = getattr(model, "get_response", None) or model
    if not callable(func):
        raise TypeError("llm_model must be callable or expose get_response")
    try:
        return func(prompt, response_format={"type": "json_object", "schema": TASK_RESPONSE_SCHEMA}, stream=False)
    except TypeError:
        return func(prompt)


def _parse_plan(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        text = raw.strip()
        match = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, flags=re.IGNORECASE | re.DOTALL)
        if match:
            text = match.group(1).strip()
        try:
            value = json.loads(text)
        except json.JSONDecodeError:
            value = _scan_json(text)
        if isinstance(value, dict):
            return value
        return {"steps": [], "final_text": text}
    return {"steps": [], "final_text": ""}


def _scan_json(text: str) -> Any:
    decoder = json.JSONDecoder()
    for index, char in enumerate(text):
        if char != "{":
            continue
        try:
            value, _ = decoder.raw_decode(text[index:])
            return value
        except json.JSONDecodeError:
            continue
    return None


def _failed_from_task(task: Any, error_type: str, message: str) -> TaskResult:
    return new_task_result(
        task_id=getattr(task, "task_id", "task_unknown") or "task_unknown",
        trace_id=getattr(task, "trace_id", "trace_unknown") or "trace_unknown",
        status="failed",
        result_text="任务处理失败了。",
        data={
            "user_id": getattr(task, "user_id", "01") or "01",
            "channel_id": getattr(task, "channel_id", "cli") or "cli",
            "parent_message_id": getattr(task, "parent_message_id", "") or "",
        },
        error={"type": error_type, "message": message},
    )
