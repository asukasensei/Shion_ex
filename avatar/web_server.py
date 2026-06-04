from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Any

from avatar.png_renderer import PngAvatarRenderer
from contracts.presentation import AvatarPlan


class AvatarServer:
    def __init__(
        self,
        broadcaster: Callable[[dict[str, Any]], None] | None = None,
        *,
        config: dict[str, Any] | None = None,
        renderer: Any | None = None,
    ) -> None:
        self.config = config or {}
        self.mode = _avatar_mode(self.config)
        self._running = False
        self._broadcaster = broadcaster
        self._renderer = renderer if renderer is not None else _build_renderer(self.mode, self.config)
        self.events: list[dict[str, Any]] = []
        self.last_error: str | None = None

    def start(self) -> None:
        self._running = True
        if self._renderer is not None and hasattr(self._renderer, "start"):
            try:
                self._renderer.start()
            except Exception as error:
                self.last_error = str(error)

    def stop(self) -> None:
        self._running = False
        if self._renderer is not None and hasattr(self._renderer, "stop"):
            try:
                self._renderer.stop()
            except Exception as error:
                self.last_error = str(error)

    def post_avatar_plan(self, plan: AvatarPlan) -> None:
        if not isinstance(plan, AvatarPlan):
            raise TypeError("plan must be an AvatarPlan")
        event = {
            "type": "avatar_plan",
            "plan": asdict(plan),
            "mode": self.mode,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "server_running": self._running,
        }
        self.events.append(event)
        if self.mode == "png":
            self._render_png(plan, event)
            return
        if self._broadcaster is None:
            return
        try:
            self._broadcaster(event)
        except Exception as error:
            self.last_error = str(error)

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def last_event(self) -> dict[str, Any] | None:
        if not self.events:
            return None
        return self.events[-1]

    def _render_png(self, plan: AvatarPlan, event: dict[str, Any]) -> None:
        if self._renderer is None:
            self.last_error = "png renderer is not available"
            event["error"] = {"message": self.last_error}
            return
        try:
            result = self._renderer.render(plan)
        except Exception as error:
            self.last_error = str(error)
            event["error"] = {
                "message": str(error),
                "error_type": type(error).__name__,
            }
            return
        to_dict = getattr(result, "to_dict", None)
        event["render_result"] = to_dict() if callable(to_dict) else result
        renderer_error = getattr(self._renderer, "last_error", None)
        display = getattr(self._renderer, "display", None)
        display_error = getattr(display, "last_error", None)
        if renderer_error or display_error:
            self.last_error = str(renderer_error or display_error)
            event["error"] = {
                "message": self.last_error,
                "error_type": "PngDisplayError" if display_error else "PngRendererError",
            }


def _avatar_mode(config: dict[str, Any]) -> str:
    mode = str(config.get("mode") or config.get("renderer") or "live2d").strip().lower()
    if mode in {"png", "static_png", "image", "image_png"}:
        return "png"
    return "live2d"


def _build_renderer(mode: str, config: dict[str, Any]) -> Any | None:
    if mode != "png":
        return None
    return PngAvatarRenderer(config)
