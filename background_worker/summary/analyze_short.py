from __future__ import annotations


def analyze_short(records: list[dict]) -> dict:
    text = " ".join(str(record.get("summary") or record.get("user") or "") for record in records)
    return {
        "record_count": len(records),
        "mood_hint": "positive" if any(word in text.lower() for word in ["thanks", "happy", "喜欢", "开心"]) else "neutral",
        "needs": [],
    }
