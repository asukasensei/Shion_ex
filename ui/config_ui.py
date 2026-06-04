from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any
from uuid import uuid4

from contracts.errors import ValidationError
from contracts.event import new_event
from event.event_bus import EventBus
from storage_client.file_store import FileStore


ALLOWED_UPDATE_SECTIONS = {
    "llm",
    "llm_provider",
    "tts",
    "avatar",
    "channel",
    "channels",
    "heartbeat",
    "storage",
}
SENSITIVE_KEYS = {"api", "api_key", "apikey", "key", "secret", "token", "password"}
MASK = "****"


class ConfigUIService:
    def __init__(
        self,
        config_path: str | Path = "config/config.json",
        *,
        file_store: FileStore | None = None,
        event_bus: EventBus | None = None,
        backup: bool = True,
    ) -> None:
        self.config_path = str(config_path)
        self.file_store = file_store or FileStore(Path.cwd())
        self.event_bus = event_bus
        self.backup = backup

    def read_config(self, *, mask: bool = True) -> dict[str, Any]:
        config = self._read_raw_config()
        return mask_sensitive(config) if mask else deepcopy(config)

    def update_config(self, patch: dict[str, Any], *, trace_id: str | None = None) -> dict[str, Any]:
        self._validate_patch(patch)
        current = self._read_raw_config()
        updated = _deep_merge_preserving_masked_secrets(current, patch)
        self._validate_config_shape(updated)
        if self.backup:
            self._write_backup(current)
        self.file_store.atomic_write_json(self.config_path, updated)
        self._emit_config_updated(patch, trace_id or f"trace_{uuid4().hex}")
        return mask_sensitive(updated)

    def update_section(
        self,
        section: str,
        values: dict[str, Any],
        *,
        trace_id: str | None = None,
    ) -> dict[str, Any]:
        if section not in ALLOWED_UPDATE_SECTIONS:
            raise ValidationError(f"section is not editable from UI: {section}")
        return self.update_config({section: values}, trace_id=trace_id)

    def _read_raw_config(self) -> dict[str, Any]:
        data = self.file_store.read_json(self.config_path, default={})
        if data is None:
            return {}
        if not isinstance(data, dict):
            raise ValidationError("config root must be a dict")
        return deepcopy(data)

    def _validate_patch(self, patch: dict[str, Any]) -> None:
        if not isinstance(patch, dict):
            raise ValidationError("config patch must be a dict")
        for section, value in patch.items():
            if section not in ALLOWED_UPDATE_SECTIONS:
                raise ValidationError(f"section is not editable from UI: {section}")
            if not isinstance(value, dict):
                raise ValidationError(f"{section} config must be a dict")
        self._validate_config_shape(patch, allow_partial=True)

    def _validate_config_shape(self, config: dict[str, Any], *, allow_partial: bool = False) -> None:
        if not isinstance(config, dict):
            raise ValidationError("config must be a dict")
        for section in ("llm", "llm_provider", "tts"):
            if section in config:
                self._validate_provider_config(section, config[section])
        if "avatar" in config:
            self._require_dict("avatar", config["avatar"])
            self._validate_optional_bool("avatar.enabled", config["avatar"].get("enabled"))
        if "channel" in config:
            self._require_dict("channel", config["channel"])
        if "channels" in config:
            self._require_dict("channels", config["channels"])
        if "heartbeat" in config:
            heartbeat = self._require_dict("heartbeat", config["heartbeat"])
            self._validate_optional_bool("heartbeat.enabled", heartbeat.get("enabled"))
            interval = heartbeat.get("interval_seconds")
            if interval is not None and (not isinstance(interval, int) or interval <= 0):
                raise ValidationError("heartbeat.interval_seconds must be a positive integer")
        if "storage" in config:
            storage = self._require_dict("storage", config["storage"])
            for key, value in storage.items():
                if key.endswith("_path") and not isinstance(value, str):
                    raise ValidationError(f"storage.{key} must be a string")
        if not allow_partial:
            return

    def _validate_provider_config(self, section: str, value: Any) -> None:
        provider = self._require_dict(section, value)
        for key in ("provider", "model", "url", "api", "api_key"):
            if key in provider and provider[key] is not None and not isinstance(provider[key], str):
                raise ValidationError(f"{section}.{key} must be a string")
        self._validate_optional_bool(f"{section}.enabled", provider.get("enabled"))

    def _require_dict(self, name: str, value: Any) -> dict[str, Any]:
        if not isinstance(value, dict):
            raise ValidationError(f"{name} config must be a dict")
        return value

    def _validate_optional_bool(self, name: str, value: Any) -> None:
        if value is not None and not isinstance(value, bool):
            raise ValidationError(f"{name} must be a bool")

    def _write_backup(self, current: dict[str, Any]) -> None:
        if not current:
            return
        self.file_store.atomic_write_json(f"{self.config_path}.bak", current)

    def _emit_config_updated(self, patch: dict[str, Any], trace_id: str) -> None:
        if self.event_bus is None:
            return
        event = new_event(
            type="config_updated",
            payload={
                "sections": sorted(patch.keys()),
                "config_path": self.config_path,
            },
            trace_id=trace_id,
            source="ui",
            priority="immediate",
        )
        self.event_bus.push(event)


def mask_sensitive(value: Any) -> Any:
    if isinstance(value, dict):
        masked: dict[str, Any] = {}
        for key, item in value.items():
            if _is_sensitive_key(key) and isinstance(item, str):
                masked[key] = _mask_secret(item)
            else:
                masked[key] = mask_sensitive(item)
        return masked
    if isinstance(value, list):
        return [mask_sensitive(item) for item in value]
    return deepcopy(value)


def _deep_merge_preserving_masked_secrets(current: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    merged = deepcopy(current)
    for key, value in patch.items():
        current_value = merged.get(key)
        if isinstance(current_value, dict) and isinstance(value, dict):
            merged[key] = _deep_merge_preserving_masked_secrets(current_value, value)
            continue
        if _is_sensitive_key(key) and isinstance(value, str) and _is_masked_value(value):
            continue
        merged[key] = deepcopy(value)
    return merged


def _is_sensitive_key(key: str) -> bool:
    lowered = key.lower()
    return lowered in SENSITIVE_KEYS or lowered.endswith("_key") or lowered.endswith("_token")


def _is_masked_value(value: str) -> bool:
    return MASK in value


def _mask_secret(secret: str) -> str:
    if not secret:
        return ""
    if len(secret) <= 4:
        return MASK
    return f"{secret[:2]}{MASK}{secret[-2:]}"
