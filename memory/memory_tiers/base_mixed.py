from __future__ import annotations

from contracts.memory import MemoryRecord


class MixedMemoryRetriever:
    def __init__(self, vector_client: object | None = None, graph_client: object | None = None) -> None:
        self.vector_client = vector_client
        self.graph_client = graph_client

    def search(self, query: str, filters: dict | None = None) -> list[MemoryRecord]:
        vector_results: list[MemoryRecord] = []
        graph_results: list[MemoryRecord] = []
        if self.vector_client is not None:
            try:
                vector_results = self.vector_client.search(query, 10, filters)
            except Exception:
                vector_results = []
        if self.graph_client is not None:
            try:
                graph_results = self.graph_client.search_related(query)
            except Exception:
                graph_results = []
        return self.merge_results(vector_results, graph_results)

    def merge_results(self, vector_results: list, graph_results: list) -> list[MemoryRecord]:
        merged: dict[str, MemoryRecord] = {}
        for item in vector_results:
            if isinstance(item, MemoryRecord):
                merged[item.memory_id] = item
        for item in graph_results:
            if isinstance(item, MemoryRecord):
                merged.setdefault(item.memory_id, item)
        return sorted(merged.values(), key=lambda record: record.importance, reverse=True)
