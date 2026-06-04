from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from model_use.model import EmbeddingModel, ModelError


DEFAULT_QWEN_EMBEDDING_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1/embeddings"


class QwenEmbedding(EmbeddingModel):
    def __init__(self, config: dict[str, Any]) -> None:
        self.config = dict(config)
        self.model = str(self.config.get("model") or "")
        self.url = str(self.config.get("url") or DEFAULT_QWEN_EMBEDDING_URL)
        self.api_key = str(self.config.get("api_key") or self.config.get("api") or "")
        self.timeout_s = int(self.config.get("timeout_s") or 30)

    def embed(self, text: str) -> list[float]:
        if not self.model:
            raise ModelError("embedding.model is required")
        payload = {"model": self.model, "input": text}
        parsed = _post_json(self.url, payload, self.api_key, self.timeout_s)
        data = parsed.get("data")
        if not isinstance(data, list) or not data:
            raise ModelError("embedding provider response missing data")
        first = data[0]
        if not isinstance(first, dict) or not isinstance(first.get("embedding"), list):
            raise ModelError("embedding provider response missing embedding")
        return [float(value) for value in first["embedding"]]


def _post_json(url: str, payload: dict[str, Any], api_key: str, timeout_s: int) -> dict[str, Any]:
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
            data = response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")[:500]
        raise ModelError(f"embedding provider HTTP {error.code}: {detail}") from error
    except urllib.error.URLError as error:
        raise ModelError(f"embedding provider request failed: {error.reason}") from error
    try:
        parsed = json.loads(data)
    except json.JSONDecodeError as error:
        raise ModelError("embedding provider returned non-JSON response") from error
    if not isinstance(parsed, dict):
        raise ModelError("embedding provider returned invalid JSON shape")
    return parsed
