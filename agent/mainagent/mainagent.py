from __future__ import annotations

import inspect
import json
import re
from dataclasses import asdict, is_dataclass
from typing import Any

from agent.mainagent.handle_final_text import normalize_final_text
from contracts.message import Message
from contracts.response import AgentResponse, new_agent_response
from contracts.state import MessageState
from contracts.task import TaskRequest, new_task_request, task_result_from_dict
from prompting.chat_compose import ChatPromptComposer, MODEL_OUTPUT_SCHEMA_VERSION, RESPONSE_SCHEMA


DEFAULT_CHAT_FALLBACK = "我刚才没能稳定整理好回复，但我在这里。你可以再说一遍，我会接住。"
DEFAULT_TASK_ACK = "我先去处理这个任务，完成后再把结果告诉你。"
HIDDEN_OUTPUT_KEYS = {"mental_activity", "chain_of_thought", "reasoning", "hidden_thoughts", "thoughts"}
MODEL_OUTPUT_KEYS = {"final_response", "is_task", "task", "emotion_hint", "reply_intent", "memory_hints"}
TASK_OUTPUT_KEYS = {"goal", "tools_allowed", "timeout_s", "input"}
TASK_INPUT_KEYS = {"tool", "tool_name", "args", "plan", "meta"}
TASK_INPUT_META_KEYS = {"source", "schema_version", "request_id", "note"}
EMOTION_HINT_KEYS = {"mood", "expression"}
MEMORY_HINT_KEYS = {"type", "content", "importance", "tags"}


class MainAgent:
    def __init__(
        self,
        llm_model: Any | None = None,
        *,
        model_registry: Any | None = None,
        prompt_composer: ChatPromptComposer | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> None:
        self.llm_model = llm_model or _get_llm_from_registry(model_registry)
        self.prompt_composer = prompt_composer or ChatPromptComposer()
        self.response_format = response_format or {"type": "json_object", "schema": RESPONSE_SCHEMA}

    def handle(self, state: MessageState) -> AgentResponse:
        prompt = self.prompt_composer.compose(state)
        if self.llm_model is None:
            return self.parse_model_output(
                {
                    "final_response": DEFAULT_CHAT_FALLBACK,
                    "is_task": False,
                    "emotion_hint": {"mood": "gentle", "expression": "soft_smile"},
                    "reply_intent": "fallback",
                },
                state,
            )
        try:
            raw = _call_llm(self.llm_model, prompt, self.response_format)
        except Exception as error:
            raw = {
                "final_response": DEFAULT_CHAT_FALLBACK,
                "is_task": False,
                "emotion_hint": {"mood": "apologetic", "expression": "concern"},
                "reply_intent": "fallback",
            }
        return self.parse_model_output(raw, state)

    def handle_task_result(self, message: Message) -> AgentResponse:
        meta_result = (message.meta or {}).get("task_result")
        parsed_result = None
        if isinstance(meta_result, dict):
            try:
                parsed_result = task_result_from_dict(meta_result)
            except Exception:
                parsed_result = None

        if parsed_result is None:
            final_text = normalize_final_text(message.content.text) or "任务有结果返回了，但内容为空。"
            status = "unknown"
        else:
            status = parsed_result.status
            if status == "success":
                final_text = normalize_final_text(parsed_result.result_text) or "任务完成了。"
            elif status == "timeout":
                final_text = "任务超时了，我没能在限定时间内完成。"
            elif status == "cancelled":
                final_text = "任务已取消。"
            else:
                reason = ""
                if parsed_result.error:
                    reason = parsed_result.error.get("message") or parsed_result.error.get("error") or ""
                final_text = f"任务失败了：{reason}" if reason else "任务失败了。"
        raw_model_output = _sanitize_model_output(
            {
                "final_response": final_text,
                "is_task": False,
                "emotion_hint": _task_result_emotion(status),
                "reply_intent": "task_result",
                "memory_hints": [{"type": "task_result", "content": status}],
            }
        )

        return new_agent_response(
            trace_id=message.trace_id,
            final_text=final_text,
            is_task=False,
            task_request=None,
            emotion_hint=_task_result_emotion(status),
            reply_intent="task_result",
            memory_hints=[{"type": "task_result", "content": status}],
            raw_model_output=raw_model_output,
        )

    def parse_model_output(self, raw: dict[str, Any] | str, state: MessageState) -> AgentResponse:
        parsed, _ = _parse_raw_output(raw)
        parsed = _sanitize_model_output(_strip_hidden_fields(parsed))
        raw_model_output = dict(parsed)

        final_text = normalize_final_text(_string_value(parsed, "final_response"))
        is_task = _bool_value(parsed.get("is_task", False))
        task_request: TaskRequest | None = None

        if is_task:
            task_request = self._build_task_request(parsed, state)
            if task_request is None:
                is_task = False
            elif not final_text:
                final_text = DEFAULT_TASK_ACK

        if not final_text:
            final_text = DEFAULT_CHAT_FALLBACK

        return new_agent_response(
            trace_id=getattr(state, "trace_id", ""),
            final_text=final_text,
            is_task=is_task,
            task_request=task_request,
            emotion_hint=_dict_value(parsed.get("emotion_hint")) or {"mood": "gentle", "expression": "smile"},
            reply_intent=str(parsed.get("reply_intent") or ("task" if is_task else "chat")),
            memory_hints=_list_of_dicts(parsed.get("memory_hints")),
            raw_model_output=raw_model_output,
        )

    def _build_task_request(self, parsed: dict[str, Any], state: MessageState) -> TaskRequest | None:
        task_data = parsed.get("task") if isinstance(parsed.get("task"), dict) else {}
        goal = str(task_data.get("goal") or "").strip()
        if not goal:
            return None
        tools_allowed = _string_list(task_data.get("tools_allowed") or [])
        timeout_s = _bounded_timeout(task_data.get("timeout_s") or 60)
        input_data = task_data.get("input") if isinstance(task_data.get("input"), dict) else {}
        explicit_input = _sanitize_task_input(input_data)
        explicit_meta = explicit_input.pop("meta", {})
        input_payload = {
            "user_text": _current_user_text(state),
            "model_task": {
                "goal": goal,
                "tools_allowed": tools_allowed,
                "timeout_s": timeout_s,
            },
            **explicit_input,
            "meta": {
                "source": "mainagent",
                "schema_version": MODEL_OUTPUT_SCHEMA_VERSION,
                **explicit_meta,
            },
        }
        try:
            return new_task_request(
                trace_id=getattr(state, "trace_id", "") or "trace_unknown",
                parent_message_id=getattr(getattr(state, "current_message", None), "message_id", "") or "msg_unknown",
                user_id=getattr(state, "user_id", "") or "01",
                channel_id=getattr(state, "channel_id", "") or "cli",
                goal=goal,
                input=input_payload,
                tools_allowed=tools_allowed,
                timeout_s=timeout_s,
                return_policy="message_bus",
            )
        except Exception:
            return None


def _get_llm_from_registry(model_registry: Any | None) -> Any | None:
    if model_registry is None or not hasattr(model_registry, "get_llm"):
        return None
    return model_registry.get_llm()


def _call_llm(model: Any, prompt: dict[str, Any], response_format: dict[str, Any]) -> dict[str, Any] | str:
    func = getattr(model, "get_response", None) or model
    if not callable(func):
        raise TypeError("llm_model must be callable or expose get_response")
    try:
        signature = inspect.signature(func)
    except (TypeError, ValueError):
        return func(prompt, response_format=response_format, stream=False)

    kwargs: dict[str, Any] = {}
    parameters = signature.parameters
    has_var_kwargs = any(param.kind == inspect.Parameter.VAR_KEYWORD for param in parameters.values())
    if has_var_kwargs or "response_format" in parameters:
        kwargs["response_format"] = response_format
    if has_var_kwargs or "stream" in parameters:
        kwargs["stream"] = False
    return func(prompt, **kwargs)


def _parse_raw_output(raw: dict[str, Any] | str) -> tuple[dict[str, Any], dict[str, Any]]:
    if isinstance(raw, dict):
        content = _extract_provider_content(raw)
        if isinstance(content, str) and content is not raw:
            parsed, raw_output = _parse_raw_output(content)
            raw_output["provider_raw"] = _strip_hidden_fields(raw)
            return parsed, raw_output
        return raw, {"parsed": True, "data": raw}

    if not isinstance(raw, str):
        text = "" if raw is None else str(raw)
    else:
        text = raw

    parsed = _json_from_text(text)
    if isinstance(parsed, dict):
        return parsed, {"parsed": True, "raw_text": text, "data": parsed}
    return {"final_response": text, "is_task": False}, {"parsed": False, "raw_text": text}


def _extract_provider_content(raw: dict[str, Any]) -> Any:
    choices = raw.get("choices")
    if isinstance(choices, list) and choices:
        first = choices[0]
        if isinstance(first, dict):
            message = first.get("message")
            if isinstance(message, dict) and isinstance(message.get("content"), str):
                return message["content"]
            if isinstance(first.get("text"), str):
                return first["text"]
    message = raw.get("message")
    if isinstance(message, dict) and isinstance(message.get("content"), str):
        return message["content"]
    if set(raw.keys()) <= {"content"} and isinstance(raw.get("content"), str):
        return raw["content"]
    return raw


def _json_from_text(text: str) -> dict[str, Any] | None:
    cleaned = text.strip()
    fence_match = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", cleaned, flags=re.IGNORECASE | re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    try:
        value = json.loads(cleaned)
    except json.JSONDecodeError:
        value = _scan_json_object(cleaned)
    return value if isinstance(value, dict) else None


def _scan_json_object(text: str) -> Any:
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


def _strip_hidden_fields(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: _strip_hidden_fields(item)
            for key, item in value.items()
            if str(key) not in HIDDEN_OUTPUT_KEYS
        }
    if isinstance(value, list):
        return [_strip_hidden_fields(item) for item in value]
    return value


def _sanitize_model_output(data: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(data, dict):
        data = {}
    output: dict[str, Any] = {
        "final_response": _string_value(data, "final_response", "reply", "response", "content", "text", "message"),
        "is_task": _bool_value(data.get("is_task", False)),
        "emotion_hint": _sanitize_emotion_hint(data.get("emotion_hint")),
        "reply_intent": data.get("reply_intent") if isinstance(data.get("reply_intent"), str) else "",
    }
    task = _sanitize_task_output(data.get("task"))
    if task:
        output["task"] = task
    memory_hints = _sanitize_memory_hints(data.get("memory_hints"))
    if memory_hints:
        output["memory_hints"] = memory_hints
    return {key: value for key, value in output.items() if key in MODEL_OUTPUT_KEYS}


def _sanitize_task_output(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    task: dict[str, Any] = {}
    goal = value.get("goal")
    if isinstance(goal, str):
        task["goal"] = goal
    tools_allowed = _string_list(value.get("tools_allowed"))
    if tools_allowed:
        task["tools_allowed"] = tools_allowed
    if "timeout_s" in value:
        task["timeout_s"] = _bounded_timeout(value.get("timeout_s"))
    input_data = _sanitize_task_input(value.get("input"))
    if input_data:
        task["input"] = input_data
    return {key: item for key, item in task.items() if key in TASK_OUTPUT_KEYS}


def _sanitize_task_input(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    result: dict[str, Any] = {}
    for key in ("tool", "tool_name"):
        item = value.get(key)
        if isinstance(item, str) and item.strip():
            result[key] = item.strip()
    args = value.get("args")
    if isinstance(args, dict):
        result["args"] = _json_dict(args)
    plan = _sanitize_plan(value.get("plan"))
    if plan:
        result["plan"] = plan
    meta = _sanitize_task_input_meta(value.get("meta"))
    if meta:
        result["meta"] = meta
    return {key: item for key, item in result.items() if key in TASK_INPUT_KEYS}


def _sanitize_plan(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    plan: dict[str, Any] = {}
    steps = value.get("steps")
    if isinstance(steps, list):
        sanitized_steps = []
        for step in steps:
            if not isinstance(step, dict):
                continue
            tool = step.get("tool") or step.get("tool_name")
            if not isinstance(tool, str) or not tool.strip():
                continue
            sanitized_steps.append(
                {
                    "tool": tool.strip(),
                    "args": _json_dict(step.get("args")) if isinstance(step.get("args"), dict) else {},
                }
            )
        if sanitized_steps:
            plan["steps"] = sanitized_steps
    final_text = value.get("final_text")
    if isinstance(final_text, str) and final_text.strip():
        plan["final_text"] = final_text.strip()
    return plan


def _sanitize_task_input_meta(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    meta: dict[str, Any] = {}
    for key in TASK_INPUT_META_KEYS:
        item = value.get(key)
        if isinstance(item, str) and item.strip():
            meta[key] = item.strip()
    return meta


def _sanitize_emotion_hint(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    return {
        key: item.strip()
        for key, item in value.items()
        if key in EMOTION_HINT_KEYS and isinstance(item, str) and item.strip()
    }


def _sanitize_memory_hints(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    hints: list[dict[str, Any]] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        hint: dict[str, Any] = {}
        for key in MEMORY_HINT_KEYS:
            hint_value = item.get(key)
            if key == "tags" and isinstance(hint_value, list):
                tags = [str(tag) for tag in hint_value if isinstance(tag, str) and tag.strip()]
                if tags:
                    hint[key] = tags
            elif key == "importance" and isinstance(hint_value, (int, float)):
                hint[key] = float(hint_value)
            elif isinstance(hint_value, str) and hint_value.strip():
                hint[key] = hint_value.strip()
        if hint:
            hints.append(hint)
    return hints


def _json_dict(value: dict[str, Any]) -> dict[str, Any]:
    return {str(key): _json_value(item) for key, item in value.items()}


def _json_value(value: Any) -> Any:
    if isinstance(value, dict):
        return _json_dict(value)
    if isinstance(value, list):
        return [_json_value(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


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


def _string_value(data: dict[str, Any], *keys: str) -> str:
    for key in keys:
        value = data.get(key)
        if isinstance(value, str):
            return value
    return ""


def _bool_value(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"true", "yes", "1"}
    return bool(value)


def _dict_value(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _list_of_dicts(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item) for item in value if isinstance(item, str) and item.strip()]


def _bounded_timeout(value: Any) -> int:
    try:
        timeout = int(value)
    except (TypeError, ValueError):
        timeout = 60
    return max(1, min(timeout, 600))


def _current_user_text(state: MessageState) -> str:
    message = getattr(state, "current_message", None)
    content = getattr(message, "content", None)
    text = getattr(content, "text", "")
    return text if isinstance(text, str) else ""


def _task_result_emotion(status: str) -> dict[str, str]:
    if status == "success":
        return {"mood": "gentle", "expression": "smile"}
    if status == "timeout":
        return {"mood": "apologetic", "expression": "concern"}
    if status in {"failed", "cancelled"}:
        return {"mood": "sorry", "expression": "concern"}
    return {"mood": "neutral", "expression": "neutral"}
