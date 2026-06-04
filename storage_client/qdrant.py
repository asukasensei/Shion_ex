from __future__ import annotations

from contracts.memory import MemoryRecord


class QdrantClient:
    def __init__(self, *_, **__) -> None:
        self.available = False

    def upsert(self, record: MemoryRecord) -> str:
        return record.memory_id

    def search(self, query: str, top_k: int, filters: dict | None = None) -> list[MemoryRecord]:
        return []

    def delete(self, memory_id: str) -> None:
        return None
