from __future__ import annotations

from datetime import datetime, timezone

from contracts.memory import MemoryRecord


def decide_tier(record: MemoryRecord) -> str:
    score = score_importance(record)
    if score >= 0.82:
        return "long"
    if score >= 0.55:
        return "medium"
    return "short"


def should_forget(record: MemoryRecord, now: str) -> bool:
    if record.expires_at:
        try:
            return datetime.fromisoformat(record.expires_at) <= datetime.fromisoformat(now)
        except ValueError:
            return False
    return record.importance < 0.15 and record.confidence < 0.35


def score_importance(record: MemoryRecord) -> float:
    category_bonus = {
        "personal_information": 0.18,
        "preference": 0.16,
        "relationship": 0.18,
        "negative_memory": 0.1,
        "event": 0.04,
        "emotion": 0.06,
    }.get(record.category, 0.0)
    score = record.importance * 0.65 + record.confidence * 0.25 + category_bonus
    return max(0.0, min(1.0, score))


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
