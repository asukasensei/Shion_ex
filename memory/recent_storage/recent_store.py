from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from storage_client.file_store import FileStore


def _today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


class RecentStorageApi:
    def __init__(self, *, store: FileStore | None = None, root: str | Path = ".storage/recent") -> None:
        self.store = store or FileStore()
        self.root = Path(root)
        self.session_path = str(self.root / "session.json")
        self.recent_path = str(self.root / "recent.json")
        self.daily_path = str(self.root / "daily.json")

    def append_session(self, record: dict) -> None:
        self._append_unique(self.session_path, record)

    def read_session(self) -> list[dict]:
        return self._read_list(self.session_path)

    def replace_session(self, records: list[dict]) -> None:
        self.store.atomic_write_json(self.session_path, list(records))

    def append_recent(self, record: dict) -> None:
        self._append_unique(self.recent_path, record)

    def read_recent(self) -> list[dict]:
        return self._read_list(self.recent_path)

    def append_daily(self, record: dict) -> None:
        date = str(record.get("date") or _today())
        with self.store.acquire_lock(self.daily_path):
            raw = self.store.read_json(self.daily_path, default={})
            daily = raw if isinstance(raw, dict) else {}
            records = daily.setdefault(date, [])
            if not self._contains(records, record):
                records.append(record)
            self.store.atomic_write_json(self.daily_path, daily)

    def read_daily(self, date: str | None = None) -> list[dict]:
        raw = self.store.read_json(self.daily_path, default={})
        if isinstance(raw, dict):
            return list(raw.get(date or _today(), []))
        if isinstance(raw, list):
            return raw
        return []

    def _read_list(self, path: str) -> list[dict]:
        raw = self.store.read_json(path, default=[])
        if not isinstance(raw, list):
            return []
        return [item for item in raw if isinstance(item, dict)]

    def _append_unique(self, path: str, record: dict) -> None:
        if not isinstance(record, dict):
            raise TypeError("record must be a dict")
        with self.store.acquire_lock(path):
            records = self._read_list(path)
            if not self._contains(records, record):
                records.append(record)
                self.store.atomic_write_json(path, records)

    def _contains(self, records: list[dict], record: dict) -> bool:
        keys = ("id", "record_id", "event_id", "source_event_id", "dedupe_key")
        for key in keys:
            value = record.get(key)
            if value and any(existing.get(key) == value for existing in records):
                return True
        source_ids = record.get("source_ids")
        if isinstance(source_ids, list) and source_ids:
            source_set = set(source_ids)
            for existing in records:
                existing_source_ids = existing.get("source_ids")
                if isinstance(existing_source_ids, list) and set(existing_source_ids) == source_set:
                    return True
        return False
