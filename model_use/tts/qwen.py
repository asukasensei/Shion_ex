from __future__ import annotations

import base64
import json
import uuid
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from model_use.model import ModelError, TTSModel


DEFAULT_QWEN_TTS_URL = "https://dashscope.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation"


class QwenTTS(TTSModel):
    def __init__(self, config: dict[str, Any]) -> None:
        self.config = dict(config)
        self.model = str(self.config.get("model") or "qwen3-tts-flash")
        self.url = str(self.config.get("url") or DEFAULT_QWEN_TTS_URL)
        self.api_key = str(self.config.get("api_key") or self.config.get("api") or "")
        self.timeout_s = int(self.config.get("timeout_s") or 30)
        self.output_dir = Path(str(self.config.get("output_dir") or ".output/tts")).resolve()

    def synthesize(self, text: str, voice_config: dict) -> str:
        if not self.model:
            raise ModelError("tts.model is required")
        if not self.api_key:
            raise ModelError("tts.api_key is required for qwen tts")
        payload = {
            "model": self.model,
            "input": {
                "text": text,
                "voice": voice_config.get("voice") or self.config.get("voice") or "Cherry",
                "language_type": voice_config.get("language_type") or self.config.get("language_type") or "Chinese",
            },
        }
        parsed = _post_json(self.url, payload, self.api_key, self.timeout_s)
        audio = _extract_audio(parsed, self.timeout_s)
        suffix = str(voice_config.get("response_format") or self.config.get("response_format") or "mp3").lstrip(".")
        self.output_dir.mkdir(parents=True, exist_ok=True)
        path = self.output_dir / f"tts-{uuid.uuid4().hex}.{suffix or 'mp3'}"
        path.write_bytes(audio)
        return str(path)


def _post_json(url: str, payload: dict[str, Any], api_key: str, timeout_s: int) -> dict[str, Any]:
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    request = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            data = response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")[:500]
        raise ModelError(f"tts provider HTTP {error.code}: {detail}") from error
    except urllib.error.URLError as error:
        raise ModelError(f"tts provider request failed: {error.reason}") from error
    try:
        parsed = json.loads(data)
    except json.JSONDecodeError as error:
        raise ModelError("tts provider returned non-JSON response") from error
    if not isinstance(parsed, dict):
        raise ModelError("tts provider returned invalid JSON shape")
    return parsed


def _extract_audio(parsed: dict[str, Any], timeout_s: int) -> bytes:
    output = parsed.get("output")
    if isinstance(output, dict):
        audio = output.get("audio")
        if isinstance(audio, dict):
            url = audio.get("url")
            if isinstance(url, str) and url:
                return _download_audio(url, timeout_s)
            data = audio.get("data") or audio.get("content")
            if isinstance(data, str) and data:
                return _decode_audio(data)
        url = output.get("audio_url") or output.get("url")
        if isinstance(url, str) and url:
            return _download_audio(url, timeout_s)

    data = parsed.get("audio") or parsed.get("data")
    if isinstance(data, str) and data:
        if data.startswith("http://") or data.startswith("https://"):
            return _download_audio(data, timeout_s)
        return _decode_audio(data)
    raise ModelError("tts provider response missing audio")


def _download_audio(url: str, timeout_s: int) -> bytes:
    try:
        with urllib.request.urlopen(url, timeout=timeout_s) as response:
            return response.read()
    except urllib.error.URLError as error:
        raise ModelError(f"tts audio download failed: {error.reason}") from error


def _decode_audio(data: str) -> bytes:
    if data.startswith("data:") and "," in data:
        data = data.split(",", 1)[1]
    try:
        return base64.b64decode(data)
    except Exception as error:
        raise ModelError("tts provider returned invalid audio data") from error
