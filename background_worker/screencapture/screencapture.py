from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path


class ScreenCapture:
    def __init__(self, root: str | Path = ".storage/screenshots") -> None:
        self.root = Path(root)

    def capture(self, *, enabled: bool = False) -> dict | None:
        if not enabled:
            return None
        try:
            from PIL import ImageGrab
        except Exception:
            return None
        self.root.mkdir(parents=True, exist_ok=True)
        path = self.root / f"screenshot_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.png"
        image = ImageGrab.grab()
        image.save(path)
        return {"path": str(path), "created_at": datetime.now(timezone.utc).isoformat()}
