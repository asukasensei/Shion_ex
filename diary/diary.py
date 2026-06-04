from __future__ import annotations

from pathlib import Path
from typing import Any

from storage_client.file_store import FileStore


class DiaryApi:
    def __init__(
        self,
        *,
        store: FileStore | None = None,
        root: str | Path = ".storage/diary",
        model_registry: object | None = None,
    ) -> None:
        self.store = store or FileStore()
        self.root = Path(root)
        self.model_registry = model_registry

    def read_latest(self, user_id: str) -> str | None:
        user_dir = self._user_dir(user_id)
        if not user_dir.exists():
            return None
        candidates = sorted(user_dir.glob("*.md"), key=lambda path: path.name, reverse=True)
        for path in candidates:
            text = self.store.read_text(str(path), default=None)
            if text:
                return text
        return None

    def read_by_date(self, user_id: str, date: str) -> str | None:
        return self.store.read_text(str(self._path(user_id, date)), default=None)

    def should_create(self, user_id: str, date: str) -> bool:
        return self.read_by_date(user_id, date) is None

    def create(self, user_id: str, date: str, daily_records: list[dict]) -> str:
        text = self._compose(daily_records)
        self.write(user_id, date, text)
        return text

    def write(self, user_id: str, date: str, text: str) -> None:
        self.store.atomic_write_text(str(self._path(user_id, date)), text.strip() + "\n")

    def _path(self, user_id: str, date: str) -> Path:
        return self._user_dir(user_id) / f"{date}.md"

    def _user_dir(self, user_id: str) -> Path:
        safe = "".join(ch if ch.isalnum() or ch in {"-", "_"} else "_" for ch in user_id)
        return self.root / safe

    def _compose(self, daily_records: list[dict[str, Any]]) -> str:
        header = "<!-- generator: fallback_heuristic_diary; llm_source: ModelRegistry required -->\n"
        if not daily_records:
            return header + (
                "Today was quiet. I did not collect enough shared moments to write much, "
                "so I will keep only this small marker and wait for the next real exchange."
            )
        snippets: list[str] = []
        for record in daily_records[-6:]:
            summary = str(record.get("summary") or "").strip()
            if not summary:
                user = str(record.get("user") or "").strip()
                agent = str(record.get("agent") or "").strip()
                summary = f"{user} {agent}".strip()
            if summary:
                snippets.append(" ".join(summary.split())[:160])
        body = " ".join(snippets)
        if len(body) > 260:
            body = body[:257] + "..."
        return header + (
            "Today I kept a compact memory of our conversation. "
            f"The moments that stood out were: {body}. "
            "The important part is not only what happened, but that I have one more clue "
            "about how to understand the user next time."
        )
