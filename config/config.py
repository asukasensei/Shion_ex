from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

from contracts.errors import ValidationError
from storage_client.file_store import FileStore


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = PROJECT_ROOT / "config"
DEFAULT_CONFIG_PATH = CONFIG_DIR / "config.json"
DEFAULT_EXAMPLE_PATH = CONFIG_DIR / "config.example.json"


DEFAULT_CONFIG: dict[str, Any] = {
    "persona": {
        "mainagent_prompt_path": "config/mainagent.md",
    },
    "llm_provider": {
        "provider": "mock",
        "model": "mock-chat",
        "url": "",
        "api_key": "",
        "timeout_s": 30,
        "temperature": 0.7,
        "max_tokens": 1024,
        "top_p": 1.0,
    },
    "embedding": {
        "provider": "mock",
        "model": "mock-embedding",
        "url": "",
        "api_key": "",
        "dimension": 8,
        "timeout_s": 30,
    },
    "tts": {
        "provider": "mock",
        "model": "mock-tts",
        "url": "",
        "api_key": "",
        "output_dir": ".output/tts",
        "timeout_s": 30,
        "tts_parallelism": 2,
        "voice": "alloy",
        "response_format": "mp3",
    },
    "provider_defaults": {
        "llm": {
            "openai": {
                "provider": "openai",
                "model": "gpt-4.1-mini",
                "url": "https://api.openai.com/v1/chat/completions",
                "api_key": "",
                "timeout_s": 30,
                "temperature": 0.7,
                "max_tokens": 1024,
                "top_p": 1.0,
            },
            "deepseek": {
                "provider": "deepseek",
                "model": "deepseek-chat",
                "url": "https://api.deepseek.com/chat/completions",
                "api_key": "",
                "timeout_s": 30,
                "temperature": 0.7,
                "max_tokens": 1024,
                "top_p": 1.0,
            },
            "qwen": {
                "provider": "qwen",
                "model": "qwen-plus",
                "url": "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions",
                "api_key": "",
                "timeout_s": 30,
                "temperature": 0.7,
                "max_tokens": 1024,
                "top_p": 1.0,
            },
        },
        "embedding": {
            "qwen": {
                "provider": "qwen",
                "model": "text-embedding-v4",
                "url": "https://dashscope.aliyuncs.com/compatible-mode/v1/embeddings",
                "api_key": "",
                "dimension": 1024,
                "timeout_s": 30,
            },
        },
        "tts": {
            "openai": {
                "provider": "openai",
                "model": "gpt-4o-mini-tts",
                "url": "https://api.openai.com/v1/audio/speech",
                "api_key": "",
                "voice": "alloy",
                "response_format": "mp3",
                "output_dir": ".output/tts",
                "timeout_s": 30,
                "tts_parallelism": 2,
            },
            "qwen": {
                "provider": "qwen",
                "model": "qwen3-tts-flash",
                "url": "https://dashscope.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation",
                "api_key": "",
                "voice": "Cherry",
                "response_format": "mp3",
                "output_dir": ".output/tts",
                "timeout_s": 30,
                "tts_parallelism": 2,
            },
            "doubao": {
                "provider": "doubao",
                "model": "",
                "url": "",
                "api_key": "",
                "voice": "",
                "response_format": "mp3",
                "output_dir": ".output/tts",
                "timeout_s": 30,
                "tts_parallelism": 2,
            },
        },
    },
    "avatar": {
        "enabled": True,
        "mode": "png",
        "model_path": "",
        "expression_dir": "avatar/character/expression",
        "fallback_expression": "normal",
        "desktop_window": True,
        "window": {
            "x": 80,
            "y": 80,
            "max_width": 420,
            "max_height": 720,
            "scale": 1.0,
            "draggable": True,
            "click_through": True,
            "drag_modifier": "shift",
            "transparent_background": True,
            "transparent_color": "#ff00ff",
            "title": "Shion Avatar",
        },
        "expressions": {
            "neutral": "normal.png",
            "normal": "normal.png",
            "smile": "happy.png",
            "soft_smile": "happy.png",
            "happy": "happy.png",
            "comfort": "comfort.png",
            "concern": "comfort.png",
            "sad": "sad.png",
            "angry": "angry.png",
            "surprised": "surprise.png",
            "surprise": "surprise.png",
            "shy": "shy.png",
            "serious": "normal.png",
        },
    },
    "storage": {
        "root": ".storage",
        "file_store": {
            "encoding": "utf-8",
        },
        "vector": {
            "provider": "file",
        },
    },
    "channels": {
        "cli": {
            "enabled": True,
            "type": "cli",
        },
    },
    "heartbeat": {
        "enabled": True,
        "frequency_min_s": 600,
        "frequency_max_s": 1800,
        "screencapture": {
            "enabled": False,
            "interval_s": 300,
        },
    },
    "tools": {
        "writable_roots": ["."],
        "shell": {
            "enabled": True,
            "timeout_s": 30,
            "allow_dangerous": False,
        },
    },
    "skills": {
        "root": "tools/skills",
    },
}


class Config:
    def __init__(
        self,
        config_path: str | Path | None = None,
        example_path: str | Path | None = None,
        file_store: FileStore | None = None,
    ) -> None:
        self.config_path = Path(config_path or DEFAULT_CONFIG_PATH).resolve()
        self.example_path = Path(example_path or DEFAULT_EXAMPLE_PATH).resolve()
        self.file_store = file_store or FileStore()
        self.data: dict[str, Any] = {}

    def load(self) -> None:
        self.ensure_config_file()
        raw = self.file_store.read_json(str(self.config_path), default=None)
        if raw is None:
            raw = {}
        if not isinstance(raw, dict):
            raise ValidationError("config root must be a JSON object")
        self.data = _merge_dicts(DEFAULT_CONFIG, raw)
        self._validate()

    def ensure_config_file(self) -> None:
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        self.example_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.example_path.exists():
            self.file_store.atomic_write_json(str(self.example_path), DEFAULT_CONFIG)
        if self.config_path.exists():
            return

        example = self.file_store.read_json(str(self.example_path), default=DEFAULT_CONFIG)
        if not isinstance(example, dict):
            example = DEFAULT_CONFIG
        self.file_store.atomic_write_json(str(self.config_path), example)

    def get_llm_provider(self) -> dict:
        self._ensure_loaded()
        return _provider_section(self.data, "llm_provider", "llm")

    def get_embedding(self) -> dict:
        self._ensure_loaded()
        return _provider_section(self.data, "embedding", "embedding")

    def get_tts(self) -> dict:
        self._ensure_loaded()
        return _provider_section(self.data, "tts", "tts")

    def get_avatar(self) -> dict:
        self._ensure_loaded()
        return _copy_section(self.data, "avatar")

    def get_persona(self) -> dict:
        self._ensure_loaded()
        return _copy_section(self.data, "persona")

    def get_mainagent_prompt(self) -> str:
        self._ensure_loaded()
        persona = self.get_persona()
        path = persona.get("mainagent_prompt_path") or "config/mainagent.md"
        resolved = _resolve_project_path(str(path))
        text = self.file_store.read_text(str(resolved), default="")
        return text or ""

    def get_storage(self) -> dict:
        self._ensure_loaded()
        return _copy_section(self.data, "storage")

    def get_channel(self, channel_id: str) -> dict:
        self._ensure_loaded()
        if not isinstance(channel_id, str) or not channel_id.strip():
            raise ValidationError("channel_id must be a non-empty string")
        channels = self.data.get("channels")
        if not isinstance(channels, dict):
            raise ValidationError("config.channels must be an object")
        channel = channels.get(channel_id)
        if channel is None:
            return {"channel_id": channel_id, "enabled": False}
        if not isinstance(channel, dict):
            raise ValidationError(f"config.channels.{channel_id} must be an object")
        result = copy.deepcopy(channel)
        result.setdefault("channel_id", channel_id)
        return result

    def get_heartbeat(self) -> dict:
        self._ensure_loaded()
        return _copy_section(self.data, "heartbeat")

    def get_provider_defaults(self) -> dict:
        self._ensure_loaded()
        return _copy_section(self.data, "provider_defaults")

    def sanitized(self) -> dict[str, Any]:
        self._ensure_loaded()
        return _redact_secrets(self.data)

    def _ensure_loaded(self) -> None:
        if not self.data:
            self.load()

    def _validate(self) -> None:
        for section in (
            "persona",
            "llm_provider",
            "embedding",
            "tts",
            "provider_defaults",
            "avatar",
            "storage",
            "channels",
            "heartbeat",
        ):
            if section not in self.data:
                raise ValidationError(f"missing config section: {section}")

        for section in ("llm_provider", "embedding", "tts"):
            value = self.data.get(section)
            if not isinstance(value, dict):
                raise ValidationError(f"config.{section} must be an object")
            provider = value.get("provider")
            if not isinstance(provider, str) or not provider.strip():
                raise ValidationError(f"config.{section}.provider must be a non-empty string")

        for section in ("persona", "provider_defaults", "avatar", "storage", "channels", "heartbeat"):
            if not isinstance(self.data.get(section), dict):
                raise ValidationError(f"config.{section} must be an object")

        avatar = self.data["avatar"]
        mode = avatar.get("mode", "live2d")
        if not isinstance(mode, str) or mode.strip().lower() not in {"live2d", "png", "static_png", "image", "image_png"}:
            raise ValidationError("config.avatar.mode must be live2d or png")
        expressions = avatar.get("expressions")
        if not isinstance(expressions, dict):
            raise ValidationError("config.avatar.expressions must be an object")
        expression_dir = avatar.get("expression_dir")
        if expression_dir is not None and not isinstance(expression_dir, str):
            raise ValidationError("config.avatar.expression_dir must be a string")
        _validate_avatar_window(avatar.get("window"))

        persona_path = self.data["persona"].get("mainagent_prompt_path")
        if not isinstance(persona_path, str) or not persona_path.strip():
            raise ValidationError("config.persona.mainagent_prompt_path must be a non-empty string")

        heartbeat = self.data["heartbeat"]
        min_s = heartbeat.get("frequency_min_s")
        max_s = heartbeat.get("frequency_max_s")
        if not isinstance(min_s, int) or min_s <= 0:
            raise ValidationError("config.heartbeat.frequency_min_s must be a positive integer")
        if not isinstance(max_s, int) or max_s < min_s:
            raise ValidationError("config.heartbeat.frequency_max_s must be an integer >= frequency_min_s")


def _copy_section(data: dict[str, Any], section: str) -> dict:
    value = data.get(section)
    if not isinstance(value, dict):
        raise ValidationError(f"config.{section} must be an object")
    return copy.deepcopy(value)


def _validate_avatar_window(window: Any) -> None:
    if window is None:
        return
    if not isinstance(window, dict):
        raise ValidationError("config.avatar.window must be an object")
    for key in ("x", "y", "max_width", "max_height"):
        value = window.get(key)
        if value is not None and not isinstance(value, int):
            raise ValidationError(f"config.avatar.window.{key} must be an integer")
    for key in ("max_width", "max_height"):
        value = window.get(key)
        if isinstance(value, int) and value <= 0:
            raise ValidationError(f"config.avatar.window.{key} must be positive")
    for key in ("draggable", "click_through", "transparent_background"):
        value = window.get(key)
        if value is not None and not isinstance(value, bool):
            raise ValidationError(f"config.avatar.window.{key} must be a boolean")
    scale = window.get("scale")
    if scale is not None and not isinstance(scale, (int, float)):
        raise ValidationError("config.avatar.window.scale must be a number")
    if isinstance(scale, (int, float)) and scale <= 0:
        raise ValidationError("config.avatar.window.scale must be positive")
    drag_modifier = window.get("drag_modifier")
    if drag_modifier is not None:
        if not isinstance(drag_modifier, str):
            raise ValidationError("config.avatar.window.drag_modifier must be a string")
        if drag_modifier.strip().lower() not in {"none", "shift", "ctrl", "control", "alt"}:
            raise ValidationError("config.avatar.window.drag_modifier must be none, shift, ctrl, control, or alt")
    for key in ("transparent_color", "title"):
        value = window.get(key)
        if value is not None and not isinstance(value, str):
            raise ValidationError(f"config.avatar.window.{key} must be a string")


def _provider_section(data: dict[str, Any], section: str, defaults_group: str) -> dict:
    active = _copy_section(data, section)
    provider = str(active.get("provider") or "").strip().lower()
    defaults = data.get("provider_defaults")
    group = defaults.get(defaults_group) if isinstance(defaults, dict) else None
    provider_defaults = group.get(provider) if isinstance(group, dict) else None
    if isinstance(provider_defaults, dict):
        merged = _merge_dicts(provider_defaults, active)
        if not active.get("api_key") and provider_defaults.get("api_key"):
            merged["api_key"] = provider_defaults["api_key"]
        active = merged
    if not active.get("api_key"):
        inherited = _find_provider_api_key(data, provider)
        if inherited:
            active["api_key"] = inherited
    return active


def _find_provider_api_key(data: dict[str, Any], provider: str) -> str:
    defaults = data.get("provider_defaults")
    if not isinstance(defaults, dict) or not provider:
        return ""
    for group_name in ("llm", "embedding", "tts"):
        group = defaults.get(group_name)
        if not isinstance(group, dict):
            continue
        provider_config = group.get(provider)
        if isinstance(provider_config, dict) and provider_config.get("api_key"):
            return str(provider_config["api_key"])
    return ""


def _merge_dicts(defaults: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = copy.deepcopy(defaults)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _merge_dicts(merged[key], value)
        else:
            merged[key] = copy.deepcopy(value)
    return merged


def _resolve_project_path(path: str | Path) -> Path:
    candidate = Path(path)
    if not candidate.is_absolute():
        candidate = PROJECT_ROOT / candidate
    return candidate.resolve()


def _redact_secrets(value: Any) -> Any:
    if isinstance(value, dict):
        redacted = {}
        for key, item in value.items():
            lowered = str(key).lower()
            if any(token in lowered for token in ("api_key", "apikey", "secret", "token", "password")):
                redacted[key] = "***" if item else ""
            else:
                redacted[key] = _redact_secrets(item)
        return redacted
    if isinstance(value, list):
        return [_redact_secrets(item) for item in value]
    return copy.deepcopy(value)
