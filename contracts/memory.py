from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class MemoryRecord:
    memory_id: str
    user_id: str
    source_trace_id: str
    tier: str
    role: str
    category: str
    content: str
    summary: str
    confidence: float
    importance: float
    embedding_text: str
    tags: list[str] = field(default_factory=list)
    valid_from: str = ""
    last_accessed_at: str | None = None
    expires_at: str | None = None
    meta: dict[str, Any] = field(default_factory=dict)
