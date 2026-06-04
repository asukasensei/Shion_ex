from __future__ import annotations

import queue
import threading
import time
from datetime import datetime, timezone
from collections.abc import Callable
from typing import Any, TypeVar

from contracts.message import Message, validate_message
from contracts.state import MessageState

T = TypeVar("T")


class StateBuilder:
    def __init__(
        self,
        *,
        memory_api: Any | None = None,
        recent_api: Any | None = None,
        diary_api: Any | None = None,
        favorability_api: Any | None = None,
        runtime_meta: dict[str, Any] | None = None,
        cache_ttl_s: float = 1.5,
        memory_timeout_s: float = 0.35,
    ) -> None:
        self.memory_api = memory_api
        self.recent_api = recent_api
        self.diary_api = diary_api
        self.favorability_api = favorability_api
        self.runtime_meta = runtime_meta or {}
        self.cache_ttl_s = max(0.0, float(cache_ttl_s))
        self.memory_timeout_s = max(0.0, float(memory_timeout_s))
        self._cache: dict[str, tuple[float, Any]] = {}
        self._cache_lock = threading.Lock()

    def build(self, message: Message) -> MessageState:
        validate_message(message)
        diagnostics: dict[str, Any] = {}
        started_at = time.perf_counter()
        section = self._read_session(diagnostics)
        recent = self._read_recent(diagnostics)
        related_memory = self._search_memory(message, diagnostics)
        diary = self._read_diary(message.user_id, diagnostics)
        favorability = self._read_favorability(message.user_id, diagnostics)
        runtime_meta = dict(self.runtime_meta)
        diagnostics["total_ms"] = _elapsed_ms(started_at)
        runtime_meta["state_builder"] = diagnostics
        return MessageState(
            trace_id=message.trace_id,
            user_id=message.user_id,
            channel_id=message.channel_id,
            session_id=message.session_id,
            current_message=message,
            section=section,
            recent=recent,
            related_memory=related_memory,
            diary=diary,
            intent=None,
            favorability=favorability,
            media=message.content.media,
            time_now=datetime.now(timezone.utc).isoformat(),
            runtime_meta=runtime_meta,
        )

    def _read_session(self, diagnostics: dict[str, Any]) -> list[dict[str, Any]]:
        return self._cached_read(
            "session",
            "session",
            self._read_session_uncached,
            [],
            diagnostics,
        )

    def _read_session_uncached(self) -> list[dict[str, Any]]:
        return _compact_dialogue_records(_safe_list_call(self.recent_api, "read_session"))

    def _read_recent(self, diagnostics: dict[str, Any]) -> list[dict[str, Any]]:
        return self._cached_read(
            "recent",
            "recent",
            self._read_recent_uncached,
            [],
            diagnostics,
        )

    def _read_recent_uncached(self) -> list[dict[str, Any]]:
        return _compact_dialogue_records(_safe_list_call(self.recent_api, "read_recent"))

    def _search_memory(self, message: Message, diagnostics: dict[str, Any]) -> list[dict[str, Any]]:
        if self.memory_api is None or not hasattr(self.memory_api, "search"):
            return []
        query = message.content.text.strip().lower()
        cache_key = f"memory:{message.user_id}:{query}"
        cached = self._cache_get(cache_key)
        if cached is not None:
            diagnostics["memory"] = {"cached": True, "duration_ms": 0.0}
            return cached

        started_at = time.perf_counter()

        def read_memory() -> list[dict[str, Any]]:
            records = self.memory_api.search(message.content.text, user_id=message.user_id, top_k=5)
            return [_plain_record(record) for record in records]

        try:
            records, timed_out = _call_with_timeout(read_memory, [], self.memory_timeout_s)
        except Exception:
            diagnostics["memory"] = {"cached": False, "failed": True, "duration_ms": _elapsed_ms(started_at)}
            return []
        diagnostics["memory"] = {
            "cached": False,
            "timed_out": timed_out,
            "duration_ms": _elapsed_ms(started_at),
        }
        if not timed_out:
            self._cache_set(cache_key, records)
        return records

    def _read_diary(self, user_id: str, diagnostics: dict[str, Any]) -> str | None:
        return self._cached_read(
            f"diary:{user_id}",
            "diary",
            lambda: _safe_optional_text_call(self.diary_api, "read_latest", user_id),
            None,
            diagnostics,
        )

    def _read_favorability(self, user_id: str, diagnostics: dict[str, Any]) -> dict[str, Any]:
        return self._cached_read(
            f"favorability:{user_id}",
            "favorability",
            lambda: _safe_dict_call(self.favorability_api, "read", user_id),
            {},
            diagnostics,
        )

    def _cached_read(
        self,
        cache_key: str,
        diagnostic_key: str,
        reader: Callable[[], T],
        default: T,
        diagnostics: dict[str, Any],
    ) -> T:
        cached = self._cache_get(cache_key)
        if cached is not None:
            diagnostics[diagnostic_key] = {"cached": True, "duration_ms": 0.0}
            return cached
        started_at = time.perf_counter()
        try:
            value = reader()
        except Exception:
            diagnostics[diagnostic_key] = {"cached": False, "failed": True, "duration_ms": _elapsed_ms(started_at)}
            return default
        diagnostics[diagnostic_key] = {"cached": False, "duration_ms": _elapsed_ms(started_at)}
        self._cache_set(cache_key, value)
        return value

    def _cache_get(self, key: str) -> Any | None:
        if self.cache_ttl_s <= 0:
            return None
        now = time.monotonic()
        with self._cache_lock:
            item = self._cache.get(key)
            if item is None:
                return None
            expires_at, value = item
            if expires_at < now:
                self._cache.pop(key, None)
                return None
            return value

    def _cache_set(self, key: str, value: Any) -> None:
        if self.cache_ttl_s <= 0:
            return
        with self._cache_lock:
            self._cache[key] = (time.monotonic() + self.cache_ttl_s, value)


def _call_with_timeout(func: Callable[[], T], default: T, timeout_s: float) -> tuple[T, bool]:
    if timeout_s <= 0:
        return func(), False
    result_queue: queue.Queue[tuple[bool, Any]] = queue.Queue(maxsize=1)

    def run() -> None:
        try:
            result_queue.put((True, func()))
        except Exception as error:
            result_queue.put((False, error))

    thread = threading.Thread(target=run, name="state-builder-timeout-read", daemon=True)
    thread.start()
    try:
        success, value = result_queue.get(timeout=timeout_s)
    except queue.Empty:
        return default, True
    if success:
        return value, False
    raise value


def _safe_list_call(api: Any | None, method_name: str) -> list[dict[str, Any]]:
    if api is None:
        return []
    method = getattr(api, method_name, None)
    if not callable(method):
        return []
    records = method()
    return records if isinstance(records, list) else []


def _safe_optional_text_call(api: Any | None, method_name: str, *args: Any) -> str | None:
    if api is None:
        return None
    method = getattr(api, method_name, None)
    if not callable(method):
        return None
    text = method(*args)
    return text if isinstance(text, str) else None


def _safe_dict_call(api: Any | None, method_name: str, *args: Any) -> dict[str, Any]:
    if api is None:
        return {}
    method = getattr(api, method_name, None)
    if not callable(method):
        return {}
    value = method(*args)
    return value if isinstance(value, dict) else {}


def _elapsed_ms(started_at: float) -> float:
    return round((time.perf_counter() - started_at) * 1000, 3)


def _plain_record(record: Any) -> dict[str, Any]:
    if isinstance(record, dict):
        return record
    data = getattr(record, "__dict__", None)
    if isinstance(data, dict):
        return dict(data)
    return {"value": record}


def _compact_dialogue_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    compacted: list[dict[str, Any]] = []
    for record in records:
        compact = _compact_dialogue_record(record)
        if compact:
            compacted.append(compact)
    return compacted


def _compact_dialogue_record(record: dict[str, Any]) -> dict[str, Any]:
    compact: dict[str, Any] = {}
    time_value = record.get("time") or record.get("created_at")
    if time_value:
        compact["time"] = str(time_value)

    summary = str(record.get("summary") or "").strip()
    if summary:
        compact["summary"] = summary

    user = str(record.get("user") or "").strip()
    agent = str(record.get("agent") or "").strip()
    subagent = str(record.get("subagent") or "").strip()
    if user:
        compact["user"] = user
    if agent:
        compact["agent"] = agent
    if subagent:
        compact["subagent"] = subagent

    role = str(record.get("role") or "").strip()
    text = str(record.get("text") or "").strip()
    if role and text:
        normalized_role = "agent" if role == "assistant" else role
        if normalized_role in {"user", "agent", "subagent"}:
            compact[normalized_role] = text

    items = record.get("items")
    if isinstance(items, list):
        compact_items = [_compact_dialogue_record(item) for item in items if isinstance(item, dict)]
        compact_items = [item for item in compact_items if item]
        if compact_items:
            compact["items"] = compact_items

    return compact
