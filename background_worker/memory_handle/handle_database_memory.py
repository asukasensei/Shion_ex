from __future__ import annotations

from datetime import datetime, timezone

from memory.api_layer import MemoryApi
from memory.memory_tiers.policy import decide_tier, should_forget


def maintain_memories(memory_api: MemoryApi, *, user_id: str | None = None) -> dict:
    now = datetime.now(timezone.utc).isoformat()
    records = memory_api.list_records(user_id=user_id)
    kept = []
    removed = 0
    seen: dict[tuple[str, str, str], object] = {}
    for record in records:
        if should_forget(record, now):
            removed += 1
            continue
        key = (record.user_id, record.category, record.content.strip().lower())
        existing = seen.get(key)
        if existing is not None:
            existing.importance = max(existing.importance, record.importance)
            existing.confidence = max(existing.confidence, record.confidence)
            removed += 1
            continue
        record.tier = decide_tier(record)
        seen[key] = record
        kept.append(record)
    if user_id is None:
        memory_api.replace_all(kept)
    else:
        others = [record for record in memory_api.list_records() if record.user_id != user_id]
        memory_api.replace_all(others + kept)
    return {"kept": len(kept), "removed": removed}
