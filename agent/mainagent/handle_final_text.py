from __future__ import annotations

import json
import re

from contracts.presentation import TextChunk


_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.IGNORECASE | re.DOTALL)
_SPACE_RE = re.compile(r"[ \t\r\f\v]+")
_SENTENCE_END_RE = re.compile(r"([。！？!?；;：:，,、\n])")


def normalize_final_text(text: str) -> str:
    if not isinstance(text, str):
        text = "" if text is None else str(text)
    stripped = text.strip()
    stripped = _unwrap_json_text(stripped)
    stripped = _strip_code_fence(stripped)
    stripped = stripped.replace("\u200b", "")
    stripped = _SPACE_RE.sub(" ", stripped)
    stripped = re.sub(r"\n{3,}", "\n\n", stripped)
    return stripped.strip(" \n\t\"'")


def split_final_text(text: str, max_chunk_chars: int = 50) -> list[TextChunk]:
    normalized = normalize_final_text(text)
    if not normalized:
        return [TextChunk(index=0, text="我在这里。", pause_ms=300)]
    max_chunk_chars = max(8, int(max_chunk_chars or 50))

    chunks: list[str] = []
    for paragraph in normalized.splitlines():
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        chunks.extend(_split_paragraph(paragraph, max_chunk_chars))

    if not chunks:
        chunks = [normalized[:max_chunk_chars]]
    return [
        TextChunk(index=index, text=chunk, pause_ms=_pause_for(chunk))
        for index, chunk in enumerate(chunks)
        if chunk
    ]


def _unwrap_json_text(text: str) -> str:
    candidate = _strip_code_fence(text)
    if not (candidate.startswith("{") and candidate.endswith("}")):
        return text
    try:
        data = json.loads(candidate)
    except json.JSONDecodeError:
        return text
    if isinstance(data, dict):
        for key in ("final_response", "final_text", "response", "text"):
            value = data.get(key)
            if isinstance(value, str) and value.strip():
                return value
    return text


def _strip_code_fence(text: str) -> str:
    match = _JSON_FENCE_RE.fullmatch(text.strip())
    if match:
        return match.group(1).strip()
    return text


def _split_paragraph(paragraph: str, max_chunk_chars: int) -> list[str]:
    pieces = _punctuation_pieces(paragraph)
    chunks: list[str] = []
    current = ""
    for piece in pieces:
        if not piece:
            continue
        if len(piece) > max_chunk_chars:
            if current:
                chunks.append(current)
                current = ""
            chunks.extend(_hard_split(piece, max_chunk_chars))
            continue
        if current and len(current) + len(piece) > max_chunk_chars:
            chunks.append(current)
            current = piece
        else:
            current += piece
    if current:
        chunks.append(current)
    return [chunk.strip() for chunk in chunks if chunk.strip()]


def _punctuation_pieces(text: str) -> list[str]:
    tokens = _SENTENCE_END_RE.split(text)
    pieces: list[str] = []
    current = ""
    for token in tokens:
        if token == "":
            continue
        current += token
        if _SENTENCE_END_RE.fullmatch(token):
            pieces.append(current)
            current = ""
    if current:
        pieces.append(current)
    return pieces


def _hard_split(text: str, max_chunk_chars: int) -> list[str]:
    return [text[index : index + max_chunk_chars].strip() for index in range(0, len(text), max_chunk_chars)]


def _pause_for(chunk: str) -> int:
    if chunk.endswith(("。", "！", "？", "!", "?")):
        return 500
    if chunk.endswith(("；", ";", "：", ":")):
        return 380
    if chunk.endswith(("，", ",", "、")):
        return 250
    return 180
