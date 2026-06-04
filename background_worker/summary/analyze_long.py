from __future__ import annotations

from memory.api_layer import MemoryApi


def analyze_long(memory_api: MemoryApi, user_id: str) -> dict:
    memories = memory_api.list_records(user_id=user_id)
    categories: dict[str, int] = {}
    for memory in memories:
        categories[memory.category] = categories.get(memory.category, 0) + 1
    return {"memory_count": len(memories), "categories": categories}
