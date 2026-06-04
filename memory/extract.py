from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from contracts.memory import MemoryRecord


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_memory_id() -> str:
    return f"mem_{uuid4().hex}"


def _compact(text: str, limit: int = 180) -> str:
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[: limit - 3] + "..."


class MemoryExtractor:
    def __init__(self, model_registry: object | None = None) -> None:
        self.model_registry = model_registry

    def extract(
        self,
        dialogue: dict[str, Any],
        *,
        user_id: str,
        trace_id: str,
        memory_hints: list[dict[str, Any]] | None = None,
    ) -> list[MemoryRecord]:
        records: list[MemoryRecord] = []
        for hint in memory_hints or []:
            content = str(hint.get("content") or hint.get("summary") or "").strip()
            if content:
                records.append(self._build_record(content, user_id, trace_id, hint))

        user_text = str(dialogue.get("user") or "").strip()
        agent_text = str(dialogue.get("agent") or "").strip()
        if self._looks_memorable(user_text, agent_text):
            content = user_text if user_text else agent_text
            records.append(
                self._build_record(
                    content,
                    user_id,
                    trace_id,
                    {
                        "category": self._category_for(user_text),
                        "role": "user" if user_text else "agent",
                        "source": "fallback_heuristic_dialogue",
                        "generator": "fallback_heuristic_memory",
                        "fallback": True,
                    },
                )
            )
        return self._dedupe(records)

    def _build_record(self, content: str, user_id: str, trace_id: str, meta: dict[str, Any]) -> MemoryRecord:
        category = str(meta.get("category") or "event")
        importance = float(meta.get("importance") or self._importance_for(content, category))
        confidence = float(meta.get("confidence") or 0.65)
        summary = str(meta.get("summary") or _compact(content, 120))
        tags = meta.get("tags") if isinstance(meta.get("tags"), list) else [category]
        return MemoryRecord(
            memory_id=str(meta.get("memory_id") or _new_memory_id()),
            user_id=user_id,
            source_trace_id=trace_id,
            tier=str(meta.get("tier") or ("medium" if importance >= 0.7 else "short")),
            role=str(meta.get("role") or "user"),
            category=category,
            content=content,
            summary=summary,
            confidence=max(0.0, min(1.0, confidence)),
            importance=max(0.0, min(1.0, importance)),
            embedding_text=str(meta.get("embedding_text") or f"{summary} {content}"),
            tags=[str(tag) for tag in tags],
            valid_from=str(meta.get("valid_from") or _now_iso()),
            last_accessed_at=None,
            expires_at=meta.get("expires_at"),
            meta={key: value for key, value in meta.items() if key not in {"memory_id", "tags"}},
        )

    def _looks_memorable(self, user_text: str, agent_text: str) -> bool:
        text = user_text.lower()
        if not text:
            return False
        keywords = [
            "i like",
            "i dislike",
            "i prefer",
            "my name",
            "remember",
            "important",
            "喜欢",
            "讨厌",
            "偏好",
            "记住",
            "我叫",
            "我是",
            "我的",
        ]
        return any(keyword in text for keyword in keywords) or len(user_text) >= 40 or len(agent_text) >= 80

    def _category_for(self, text: str) -> str:
        lower = text.lower()
        if any(key in lower for key in ["like", "prefer", "喜欢", "偏好"]):
            return "preference"
        if any(key in lower for key in ["dislike", "hate", "讨厌"]):
            return "negative_memory"
        if any(key in lower for key in ["my name", "i am", "我叫", "我是", "我的"]):
            return "personal_information"
        return "event"

    def _importance_for(self, content: str, category: str) -> float:
        base = 0.55
        if category in {"personal_information", "preference", "relationship"}:
            base += 0.2
        if len(content) > 80:
            base += 0.1
        return min(base, 0.95)

    def _dedupe(self, records: list[MemoryRecord]) -> list[MemoryRecord]:
        seen: set[tuple[str, str]] = set()
        result: list[MemoryRecord] = []
        for record in records:
            key = (record.category, record.content.strip().lower())
            if key in seen:
                continue
            seen.add(key)
            result.append(record)
        return result
