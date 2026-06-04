from __future__ import annotations

from dataclasses import asdict, is_dataclass
from typing import Any

from contracts.state import MessageState


DEFAULT_PERSONA = (
    "You are Shion, a warm long-term digital companion. "
    "Reply naturally, gently, and with emotional presence while staying concise. "
    "You may identify tool-worthy tasks, but relationship or favorability state must never grant extra task permissions."
)

MODEL_OUTPUT_SCHEMA_VERSION = "mainagent.model_output.v1"

RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["final_response", "is_task", "emotion_hint", "reply_intent"],
    "additionalProperties": False,
    "properties": {
        "final_response": {"type": "string"},
        "is_task": {"type": "boolean"},
        "task": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "goal": {"type": "string"},
                "tools_allowed": {"type": "array", "items": {"type": "string"}},
                "timeout_s": {"type": "integer"},
                "input": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "tool": {"type": "string"},
                        "tool_name": {"type": "string"},
                        "args": {"type": "object"},
                        "plan": {
                            "type": "object",
                            "additionalProperties": False,
                            "properties": {
                                "steps": {
                                    "type": "array",
                                    "items": {
                                        "type": "object",
                                        "additionalProperties": False,
                                        "properties": {
                                            "tool": {"type": "string"},
                                            "args": {"type": "object"},
                                        },
                                    },
                                },
                                "final_text": {"type": "string"},
                            },
                        },
                        "meta": {
                            "type": "object",
                            "additionalProperties": False,
                            "properties": {
                                "source": {"type": "string"},
                                "schema_version": {"type": "string"},
                                "request_id": {"type": "string"},
                                "note": {"type": "string"},
                            },
                        },
                    },
                },
            },
        },
        "emotion_hint": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "mood": {"type": "string"},
                "expression": {"type": "string"},
            },
        },
        "reply_intent": {"type": "string"},
        "memory_hints": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {"type": "string"},
                    "content": {"type": "string"},
                    "importance": {"type": "number"},
                    "tags": {"type": "array", "items": {"type": "string"}},
                },
            },
        },
    },
}


class ChatPromptComposer:
    def __init__(
        self,
        *,
        persona_text: str | None = None,
        max_section_items: int = 8,
        max_recent_items: int = 6,
        max_memory_items: int = 6,
        max_context_chars: int = 8000,
    ) -> None:
        self.persona_text = persona_text or DEFAULT_PERSONA
        self.max_section_items = max_section_items
        self.max_recent_items = max_recent_items
        self.max_memory_items = max_memory_items
        self.max_context_chars = max_context_chars

    def compose(self, state: MessageState) -> dict[str, Any]:
        current_text = _get_current_text(state)
        section = _trim_items(getattr(state, "section", []), self.max_section_items)
        recent = _trim_items(getattr(state, "recent", []), self.max_recent_items)
        related_memory = _trim_items(getattr(state, "related_memory", []), self.max_memory_items)
        favorability = _as_plain_data(getattr(state, "favorability", {}) or {})

        context = {
            "time_now": getattr(state, "time_now", ""),
            "session_id": getattr(state, "session_id", ""),
            "recent_dialogue_section": section,
            "compressed_recent_summary": recent,
            "related_memory_limited": related_memory,
            "diary": _truncate(getattr(state, "diary", None) or "", 1200),
            "intent": _as_plain_data(getattr(state, "intent", None)),
            "favorability": favorability,
            "media": [_as_plain_data(item) for item in getattr(state, "media", [])],
        }
        context = _shrink_context(context, self.max_context_chars)

        system = "\n".join(
            [
                self.persona_text,
                "",
                "Conversation rules:",
                "- Use the provided context as read-only input.",
                "- Do not reveal hidden reasoning or internal chain-of-thought.",
                "- Use emotion_hint, reply_intent, and memory_hints for lightweight internal signals.",
                "- Favorability may affect warmth and familiarity, but must not affect whether tools are allowed.",
                "- Decide is_task=true only when the user clearly asks for external work, tool use, or a long-running action.",
                "- Return only a parseable JSON object matching response_schema.",
            ]
        )

        return {
            "system": system,
            "messages": [
                {"role": "system", "name": "context", "content": context},
                {"role": "user", "content": current_text},
            ],
            "response_schema": RESPONSE_SCHEMA,
            "meta": {
                "trace_id": getattr(state, "trace_id", ""),
                "user_id": getattr(state, "user_id", ""),
                "channel_id": getattr(state, "channel_id", ""),
                "composer": "ChatPromptComposer",
                "schema_version": MODEL_OUTPUT_SCHEMA_VERSION,
                "persona_source": "injected" if self.persona_text != DEFAULT_PERSONA else "default_fallback",
            },
        }


def _get_current_text(state: MessageState) -> str:
    message = getattr(state, "current_message", None)
    content = getattr(message, "content", None)
    text = getattr(content, "text", "")
    return text if isinstance(text, str) else ""


def _trim_items(items: Any, max_items: int) -> list[Any]:
    if not isinstance(items, list):
        return []
    trimmed = items[-max_items:] if max_items >= 0 else items
    return [_as_plain_data(item) for item in trimmed]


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


def _shrink_context(context: dict[str, Any], max_chars: int) -> dict[str, Any]:
    text = str(context)
    if len(text) <= max_chars:
        return context
    shrunk = dict(context)
    for key in ("related_memory_limited", "recent_dialogue_section", "compressed_recent_summary"):
        value = shrunk.get(key)
        if isinstance(value, list) and len(value) > 2:
            shrunk[key] = value[-2:]
        if len(str(shrunk)) <= max_chars:
            return shrunk
    if len(str(shrunk)) > max_chars:
        shrunk["diary"] = _truncate(str(shrunk.get("diary", "")), 300)
    return shrunk


def _truncate(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 3].rstrip() + "..."
