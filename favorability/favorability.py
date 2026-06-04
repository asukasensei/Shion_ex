from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from storage_client.file_store import FileStore


DEFAULT_STATE = {
    "favorability": 0,
    "trust": 0,
    "familiarity": 0,
    "dependency": 0,
    "intimacy_stage": "stranger",
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class FavorabilityApi:
    def __init__(self, *, store: FileStore | None = None, root: str | Path = ".storage/favorability") -> None:
        self.store = store or FileStore()
        self.root = Path(root)

    def read(self, user_id: str) -> dict:
        raw = self.store.read_json(str(self._state_path(user_id)), default=None)
        if not isinstance(raw, dict):
            return dict(DEFAULT_STATE)
        state = dict(DEFAULT_STATE)
        state.update(raw)
        state["intimacy_stage"] = self._stage_for(int(state.get("favorability") or 0))
        return state

    def update(self, user_id: str, delta: dict, reason: dict) -> dict:
        if not isinstance(delta, dict):
            raise TypeError("delta must be a dict")
        if not isinstance(reason, dict):
            raise TypeError("reason must be a dict")
        path = str(self._state_path(user_id))
        with self.store.acquire_lock(path):
            state = self.read(user_id)
            old_stage = state.get("intimacy_stage", "stranger")
            for key in ("favorability", "trust", "familiarity", "dependency"):
                state[key] = self._clamp(int(state.get(key) or 0) + int(delta.get(key) or 0))
            state["intimacy_stage"] = self._stage_for(int(state["favorability"]))
            state["updated_at"] = _now_iso()
            self.store.atomic_write_json(path, state)

        event = {
            "id": f"fav_{uuid4().hex}",
            "trace_id": reason.get("trace_id", "trace_unknown"),
            "user_id": user_id,
            "delta": delta,
            "reason": reason,
            "old_stage": old_stage,
            "new_stage": state["intimacy_stage"],
            "created_at": state["updated_at"],
        }
        self.store.append_jsonl(str(self._events_path(user_id)), event)
        return state

    def calculate_delta(self, dialogue: dict, emotion_hint: dict) -> dict:
        text = f"{dialogue.get('user', '')} {dialogue.get('agent', '')}".lower()
        positive = ["thanks", "thank you", "great", "happy", "喜欢", "开心", "谢谢"]
        negative = ["angry", "bad", "hate", "讨厌", "生气", "难过"]
        score = 1
        if any(word in text for word in positive):
            score += 1
        if any(word in text for word in negative):
            score -= 1
        if isinstance(emotion_hint, dict):
            score += int(emotion_hint.get("favorability_delta") or 0)
        return {
            "favorability": max(-2, min(3, score)),
            "trust": 1 if score > 0 else 0,
            "familiarity": 1,
            "dependency": 0,
        }

    def _state_path(self, user_id: str) -> Path:
        return self._user_dir(user_id) / "state.json"

    def _events_path(self, user_id: str) -> Path:
        return self._user_dir(user_id) / "events.jsonl"

    def _user_dir(self, user_id: str) -> Path:
        safe = "".join(ch if ch.isalnum() or ch in {"-", "_"} else "_" for ch in user_id)
        return self.root / safe

    def _clamp(self, value: int) -> int:
        return max(0, min(100, value))

    def _stage_for(self, favorability: int) -> str:
        if favorability >= 75:
            return "intimate"
        if favorability >= 45:
            return "close"
        if favorability >= 15:
            return "familiar"
        return "stranger"
