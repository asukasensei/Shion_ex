from __future__ import annotations


class Neo4jClient:
    def __init__(self, *_, **__) -> None:
        self.available = False

    def upsert_relation(self, source: str, relation: str, target: str, meta: dict) -> None:
        return None

    def search_related(self, entity: str, depth: int = 2) -> list[dict]:
        return []

    def delete_relation(self, relation_id: str) -> None:
        return None
