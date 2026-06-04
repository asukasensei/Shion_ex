from __future__ import annotations

from contracts.presentation import TextChunk


class Voice:
    def __init__(self, *, short_chunk_chars: int = 2) -> None:
        self.short_chunk_chars = max(1, int(short_chunk_chars or 2))

    def merge_short_chunks(self, chunks: list[TextChunk]) -> list[TextChunk]:
        merged_texts: list[tuple[str, int]] = []
        pending = ""
        pending_pause = 0
        for chunk in chunks:
            text = chunk.text.strip()
            if not text:
                continue
            if len(text) <= self.short_chunk_chars:
                pending = f"{pending}{text}"
                pending_pause = max(pending_pause, chunk.pause_ms)
                continue
            if pending:
                text = f"{pending}{text}"
                pending = ""
                pending_pause = max(pending_pause, chunk.pause_ms)
            merged_texts.append((text, max(pending_pause, chunk.pause_ms)))
            pending_pause = 0
        if pending:
            merged_texts.append((pending, pending_pause))
        return [
            TextChunk(index=index, text=text, pause_ms=pause_ms)
            for index, (text, pause_ms) in enumerate(merged_texts)
        ]

    def prepare_tts_payload(self, chunk: TextChunk, config: dict) -> dict:
        voice_config = dict(config or {})
        voice_config["chunk_index"] = chunk.index
        voice_config["pause_ms"] = chunk.pause_ms
        return {
            "text": chunk.text,
            "voice_config": voice_config,
        }
