from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from storage_client.file_store import FileStore


class DailySummaryApi:
    def __init__(
        self,
        *,
        store: FileStore | None = None,
        root: str | Path = ".storage/summary",
        model_registry: object | None = None,
    ) -> None:
        self.store = store or FileStore()
        self.root = Path(root)
        self.model_registry = model_registry

    def should_create(self, user_id: str, date: str) -> bool:
        return self.read(user_id, date) is None

    def read(self, user_id: str, date: str) -> dict | None:
        raw = self.store.read_json(str(self._path(user_id, date)), default=None)
        return raw if isinstance(raw, dict) else None

    def create(self, user_id: str, date: str, daily_records: list[dict]) -> dict:
        lines = []
        for record in daily_records[-12:]:
            summary = str(record.get("summary") or "").strip()
            if summary:
                lines.append(summary[:180])
        data = {
            "user_id": user_id,
            "date": date,
            "summary": " ".join(lines)[:1600],
            "record_count": len(daily_records),
            "generator": "fallback_heuristic_summary",
            "fallback": True,
            "llm_source": "ModelRegistry required for non-fallback summary",
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        self.write(user_id, date, data)
        return data

    def write(self, user_id: str, date: str, data: dict) -> None:
        self.store.atomic_write_json(str(self._path(user_id, date)), data)

    def _path(self, user_id: str, date: str) -> Path:
        safe = "".join(ch if ch.isalnum() or ch in {"-", "_"} else "_" for ch in user_id)
        return self.root / safe / f"{date}.json"
