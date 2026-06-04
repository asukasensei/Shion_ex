from __future__ import annotations

from pathlib import Path
from typing import Any

from contracts.errors import ValidationError
from storage_client.file_store import FileStore

from config.config import Config


class HeartbeatConfig:
    def __init__(
        self,
        config_path: str | Path | None = None,
        file_store: FileStore | None = None,
        config: Config | None = None,
    ) -> None:
        self.config = config or Config(config_path=config_path, file_store=file_store)
        self.data: dict[str, Any] = {}

    def load(self) -> dict:
        self.config.load()
        self.data = self.config.get_heartbeat()
        self._validate()
        return dict(self.data)

    def get_frequency_range(self) -> tuple[int, int]:
        self._ensure_loaded()
        return int(self.data["frequency_min_s"]), int(self.data["frequency_max_s"])

    def is_screencapture_enabled(self) -> bool:
        self._ensure_loaded()
        screencapture = self.data.get("screencapture", {})
        if isinstance(screencapture, dict):
            return bool(screencapture.get("enabled", False))
        return bool(self.data.get("screencapture_enabled", False))

    def _ensure_loaded(self) -> None:
        if not self.data:
            self.load()

    def _validate(self) -> None:
        min_s = self.data.get("frequency_min_s")
        max_s = self.data.get("frequency_max_s")
        if not isinstance(min_s, int) or min_s <= 0:
            raise ValidationError("heartbeat.frequency_min_s must be a positive integer")
        if not isinstance(max_s, int) or max_s < min_s:
            raise ValidationError("heartbeat.frequency_max_s must be an integer >= frequency_min_s")
