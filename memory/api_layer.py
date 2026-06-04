from __future__ import annotations

import re
from dataclasses import asdict, fields
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from contracts.memory import MemoryRecord
from storage_client.file_store import FileStore


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_memory_id() -> str:
    return f"mem_{uuid4().hex}"


def memory_record_to_dict(record: MemoryRecord) -> dict[str, Any]:
    return asdict(record)


def memory_record_from_dict(data: dict[str, Any]) -> MemoryRecord:
    names = {field.name for field in fields(MemoryRecord)}
    clean = {name: data.get(name) for name in names}
    clean["tags"] = clean.get("tags") or []
    clean["last_accessed_at"] = clean.get("last_accessed_at")
    clean["expires_at"] = clean.get("expires_at")
    clean["meta"] = clean.get("meta") or {}
    clean["memory_id"] = clean.get("memory_id") or _new_memory_id()
    clean["user_id"] = clean.get("user_id") or "01"
    clean["source_trace_id"] = clean.get("source_trace_id") or "trace_unknown"
    clean["tier"] = clean.get("tier") or "short"
    clean["role"] = clean.get("role") or "user"
    clean["category"] = clean.get("category") or "event"
    clean["content"] = clean.get("content") or ""
    clean["summary"] = clean.get("summary") or clean["content"][:120]
    clean["confidence"] = float(clean.get("confidence") or 0.5)
    clean["importance"] = float(clean.get("importance") or 0.5)
    clean["embedding_text"] = clean.get("embedding_text") or clean["summary"]
    clean["valid_from"] = clean.get("valid_from") or _now_iso()
    return MemoryRecord(**clean)


class MemoryApi:
    def __init__(
        self,
        *,
        store: FileStore | None = None,
        path: str | Path = ".storage/memory/memories.json",
        vector_client: object | None = None,
        graph_client: object | None = None,
    ) -> None:
        self.store = store or FileStore()
        self.path = str(path)
        self.vector_client = vector_client
        self.graph_client = graph_client

    def search(
        self,
        query: str,
        user_id: str,
        top_k: int = 5,
        filters: dict | None = None,
    ) -> list[MemoryRecord]:
        candidates: list[MemoryRecord] = []
        if self.vector_client is not None:
            try:
                candidates.extend(self.vector_client.search(query, top_k, filters))
            except Exception:
                candidates = []

        candidates.extend(self._read_records())
        seen: set[str] = set()
        scored: list[tuple[float, MemoryRecord]] = []
        for record in candidates:
            if record.memory_id in seen or record.user_id != user_id:
                continue
            if not self._match_filters(record, filters):
                continue
            seen.add(record.memory_id)
            scored.append((self._score(record, query), record))

        scored.sort(key=lambda item: item[0], reverse=True)
        return [record for score, record in scored[: max(top_k, 0)] if score > 0 or not query.strip()]

    def write(self, record: MemoryRecord) -> str:
        if not record.memory_id:
            record.memory_id = _new_memory_id()
        if not record.valid_from:
            record.valid_from = _now_iso()
        if not record.embedding_text:
            record.embedding_text = record.summary or record.content

        with self.store.acquire_lock(self.path):
            records = self._read_records_unlocked()
            replaced = False
            for index, existing in enumerate(records):
                if existing.memory_id == record.memory_id:
                    records[index] = record
                    replaced = True
                    break
            if not replaced:
                records.append(record)
            self.store.atomic_write_json(self.path, [memory_record_to_dict(item) for item in records])

        if self.vector_client is not None:
            try:
                self.vector_client.upsert(record)
            except Exception:
                pass
        return record.memory_id

    def update(self, memory_id: str, patch: dict) -> None:
        if not isinstance(patch, dict):
            raise TypeError("patch must be a dict")
        with self.store.acquire_lock(self.path):
            records = self._read_records_unlocked()
            for record in records:
                if record.memory_id != memory_id:
                    continue
                for key, value in patch.items():
                    if key == "meta" and isinstance(value, dict):
                        record.meta.update(value)
                    elif hasattr(record, key):
                        setattr(record, key, value)
                    else:
                        record.meta[key] = value
                self.store.atomic_write_json(self.path, [memory_record_to_dict(item) for item in records])
                return

    def delete(self, memory_id: str) -> None:
        with self.store.acquire_lock(self.path):
            records = [record for record in self._read_records_unlocked() if record.memory_id != memory_id]
            self.store.atomic_write_json(self.path, [memory_record_to_dict(item) for item in records])
        if self.vector_client is not None:
            try:
                self.vector_client.delete(memory_id)
            except Exception:
                pass

    def list_records(self, user_id: str | None = None) -> list[MemoryRecord]:
        records = self._read_records()
        if user_id is None:
            return records
        return [record for record in records if record.user_id == user_id]

    def replace_all(self, records: list[MemoryRecord]) -> None:
        self.store.atomic_write_json(self.path, [memory_record_to_dict(item) for item in records])

    def _read_records(self) -> list[MemoryRecord]:
        with self.store.acquire_lock(self.path):
            return self._read_records_unlocked()

    def _read_records_unlocked(self) -> list[MemoryRecord]:
        raw = self.store.read_json(self.path, default=[])
        if not isinstance(raw, list):
            return []
        return [memory_record_from_dict(item) for item in raw if isinstance(item, dict)]

    def _match_filters(self, record: MemoryRecord, filters: dict | None) -> bool:
        if not filters:
            return True
        for key, expected in filters.items():
            actual = getattr(record, key, record.meta.get(key))
            if isinstance(expected, (list, tuple, set)):
                if actual not in expected:
                    return False
            elif actual != expected:
                return False
        return True

    def _score(self, record: MemoryRecord, query: str) -> float:
        if not query.strip():
            return float(record.importance) + float(record.confidence)
        haystack = " ".join(
            [
                record.content,
                record.summary,
                record.embedding_text,
                " ".join(record.tags),
                record.category,
                record.tier,
            ]
        ).lower()
        needle = query.lower()
        score = 0.0
        if needle in haystack:
            score += 3.0
        query_terms = set(re.findall(r"\w+", needle))
        haystack_terms = set(re.findall(r"\w+", haystack))
        if query_terms and haystack_terms:
            score += len(query_terms & haystack_terms) / max(len(query_terms), 1) * 2.0
        score += max(0.0, float(record.importance)) * 0.7
        score += max(0.0, float(record.confidence)) * 0.3
        return score
