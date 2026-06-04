from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def build_session_record(user_text: str, agent_text: str, trace_id: str, meta: dict | None = None) -> dict:
    created_at = _now_iso()
    meta = meta or {}
    source_event_id = meta.get("source_event_id")
    record_id = f"session_{source_event_id}" if source_event_id else f"session_{uuid4().hex}"
    return {
        "id": record_id,
        "source_event_id": source_event_id,
        "dedupe_key": f"session:{source_event_id}" if source_event_id else record_id,
        "trace_id": trace_id,
        "user": user_text,
        "agent": agent_text,
        "created_at": created_at,
        "date": created_at[:10],
        "meta": meta,
    }


def should_compress_session(records: list[dict], max_count: int = 10, max_chars: int = 4000) -> bool:
    if len(records) >= max_count:
        return True
    total_chars = sum(len(str(record.get("user", ""))) + len(str(record.get("agent", ""))) for record in records)
    return total_chars >= max_chars


def compress_session_records(records: list[dict], *, max_items: int = 5) -> tuple[dict | None, list[dict]]:
    if not records:
        return None, []
    target = records[:max_items]
    remaining = records[max_items:]
    summary_parts: list[str] = []
    items: list[dict[str, str]] = []
    for item in target:
        user = " ".join(str(item.get("user", "")).split())
        agent = " ".join(str(item.get("agent", "")).split())
        created_at = str(item.get("created_at") or item.get("time") or "")
        compact_item: dict[str, str] = {}
        if created_at:
            compact_item["time"] = created_at
        if user:
            compact_item["user"] = user
        if agent:
            compact_item["agent"] = agent
        if compact_item:
            items.append(compact_item)
        if user:
            summary_parts.append(f"User: {user[:120]}")
        if agent:
            summary_parts.append(f"Shion: {agent[:120]}")
    created_at = _now_iso()
    source_ids = [item.get("id") for item in target if item.get("id")]
    digest_payload = source_ids or [target[-1].get("trace_id"), "\n".join(summary_parts)]
    digest = hashlib.sha256(json.dumps(digest_payload, sort_keys=True).encode("utf-8")).hexdigest()[:24]
    compressed = {
        "id": f"recent_{digest}",
        "dedupe_key": f"recent:{digest}",
        "trace_id": target[-1].get("trace_id") or target[0].get("trace_id") or f"trace_{uuid4().hex}",
        "summary": "\n".join(summary_parts)[:1200],
        "items": items,
        "count": len(target),
        "created_at": created_at,
        "date": created_at[:10],
        "meta": {"compression": "fallback_recent", "fallback": True},
    }
    return compressed, remaining
