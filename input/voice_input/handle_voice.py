from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from contracts.errors import ValidationError
from contracts.message import MediaItem, Message
from message.message_factory import from_voice_text


class VoiceInputHandler:
    def __init__(
        self,
        transcriber: Callable[[bytes | str], str] | None = None,
        *,
        mock_text: str = "voice input",
    ) -> None:
        self._transcriber = transcriber
        self.mock_text = mock_text

    def transcribe(self, audio: bytes | str) -> str:
        if self._transcriber is not None:
            return _normalize_transcript(self._transcriber(audio))
        if isinstance(audio, str):
            return self._transcribe_string(audio)
        if isinstance(audio, bytes):
            return self._transcribe_bytes(audio)
        raise ValidationError("audio must be bytes or str")

    def to_message(
        self,
        text: str,
        media: list[MediaItem],
        user_id: str,
        channel_id: str,
    ) -> Message:
        transcript = _normalize_transcript(text)
        if not isinstance(media, list):
            raise ValidationError("media must be a list")
        return from_voice_text(transcript, media, user_id=user_id, channel_id=channel_id)

    def _transcribe_string(self, audio: str) -> str:
        candidate = Path(audio)
        if candidate.exists() and candidate.is_file():
            try:
                return _normalize_transcript(candidate.read_text(encoding="utf-8"))
            except UnicodeDecodeError:
                return _normalize_transcript(self.mock_text)
        return _normalize_transcript(audio)

    def _transcribe_bytes(self, audio: bytes) -> str:
        if not audio:
            return ""
        try:
            decoded = audio.decode("utf-8").strip()
        except UnicodeDecodeError:
            decoded = ""
        return _normalize_transcript(decoded or self.mock_text)


def _normalize_transcript(text: str) -> str:
    if not isinstance(text, str):
        raise ValidationError("transcript must be a string")
    return text.strip()
