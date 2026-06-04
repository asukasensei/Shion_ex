from __future__ import annotations

from typing import Any

from model_use.tts.openai import OpenAITTS


class DoubaoTTS(OpenAITTS):
    """OpenAI-compatible Doubao TTS adapter skeleton.

    Set ``tts.url`` in config to the exact Doubao endpoint required by the
    deployed account. The registry keeps the provider difference isolated here.
    """

    def __init__(self, config: dict[str, Any]) -> None:
        super().__init__(dict(config))
