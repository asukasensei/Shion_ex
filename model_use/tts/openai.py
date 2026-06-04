from __future__ import annotations

import json
import uuid
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from model_use.model import ModelError, TTSModel


DEFAULT_OPENAI_TTS_URL = "https://api.openai.com/v1/audio/speech"


class OpenAITTS(TTSModel):
    def __init__(self, config: dict[str, Any]) -> None:
        self.config = dict(config)
        self.model = str(self.config.get("model") or "")
        self.url = str(self.config.get("url") or DEFAULT_OPENAI_TTS_URL)
        self.api_key = str(self.config.get("api_key") or self.config.get("api") or "")
        self.timeout_s = int(self.config.get("timeout_s") or 30)
        self.output_dir = Path(str(self.config.get("output_dir") or ".output/tts")).resolve()

    def synthesize(self, text: str, voice_config: dict) -> str:
        if not self.model:
            raise ModelError("tts.model is required")
        payload = {
            "model": self.model,
            "input": text,
            "voice": voice_config.get("voice") or self.config.get("voice") or "alloy",
            "response_format": voice_config.get("response_format") or self.config.get("response_format") or "mp3",
        }
        audio = _post_audio(self.url, payload, self.api_key, self.timeout_s)
        suffix = str(payload["response_format"]).lstrip(".") or "mp3"
        self.output_dir.mkdir(parents=True, exist_ok=True)
        path = self.output_dir / f"tts-{uuid.uuid4().hex}.{suffix}"
        path.write_bytes(audio)
        return str(path)


def _post_audio(url: str, payload: dict[str, Any], api_key: str, timeout_s: int) -> bytes:
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    request = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            return response.read()
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")[:500]
        raise ModelError(f"tts provider HTTP {error.code}: {detail}") from error
    except urllib.error.URLError as error:
        raise ModelError(f"tts provider request failed: {error.reason}") from error
