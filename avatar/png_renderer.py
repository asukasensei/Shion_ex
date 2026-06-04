from __future__ import annotations

import queue
import re
import sys
import threading
from dataclasses import asdict, dataclass
from math import ceil, isfinite
from pathlib import Path
from typing import Any

from contracts.presentation import AvatarPlan


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_EXPRESSION_DIR = PROJECT_ROOT / "avatar" / "character" / "expression"
DEFAULT_EXPRESSION_FILES = {
    "normal": "normal.png",
    "neutral": "normal.png",
    "idle": "normal.png",
    "serious": "normal.png",
    "happy": "happy.png",
    "smile": "happy.png",
    "soft_smile": "happy.png",
    "gentle": "happy.png",
    "warm": "happy.png",
    "encourage": "happy.png",
    "comfort": "comfort.png",
    "concern": "comfort.png",
    "sad": "sad.png",
    "sorry": "sad.png",
    "apologetic": "sad.png",
    "down": "sad.png",
    "angry": "angry.png",
    "annoyed": "angry.png",
    "surprise": "surprise.png",
    "surprised": "surprise.png",
    "shy": "shy.png",
}


@dataclass
class PngRenderResult:
    expression: str
    image_path: str | None
    display_text: str
    duration_ms: int | None
    fallback_used: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class ExpressionImageResolver:
    def __init__(
        self,
        *,
        expression_dir: str | Path | None = None,
        expressions: dict[str, str] | None = None,
        fallback_expression: str = "normal",
    ) -> None:
        self.expression_dir = _resolve_project_path(expression_dir or DEFAULT_EXPRESSION_DIR).resolve()
        self.expressions = dict(DEFAULT_EXPRESSION_FILES)
        self.expressions.update(_normalize_expression_map(expressions or {}))
        self.fallback_expression = _safe_name(fallback_expression, default="normal")

    def resolve(self, expression: str | None) -> PngRenderResult:
        requested = _safe_name(expression or "", default=self.fallback_expression)
        filename = self.expressions.get(requested)
        fallback_used = False
        if filename is None:
            fallback_used = True
            requested = self.fallback_expression
            filename = self.expressions.get(requested)
        if filename is None:
            raise FileNotFoundError(f"no png expression mapping for {requested!r}")
        path = self._resolve_expression_file(filename)
        if not path.exists():
            raise FileNotFoundError(f"png expression file does not exist: {path}")
        return PngRenderResult(
            expression=requested,
            image_path=str(path),
            display_text="",
            duration_ms=None,
            fallback_used=fallback_used,
        )

    def _resolve_expression_file(self, filename: str) -> Path:
        if not isinstance(filename, str) or not filename.strip():
            raise ValueError("expression filename must be a non-empty string")
        raw_path = Path(filename)
        path = raw_path if raw_path.is_absolute() else self.expression_dir / raw_path
        resolved = path.resolve()
        _ensure_inside(resolved, self.expression_dir)
        if resolved.suffix.lower() != ".png":
            raise ValueError(f"expression file must be a png: {resolved}")
        return resolved


class PngAvatarRenderer:
    def __init__(self, config: dict[str, Any] | None = None, *, display: Any | None = None) -> None:
        self.config = config or {}
        self.resolver = ExpressionImageResolver(
            expression_dir=self.config.get("expression_dir"),
            expressions=self.config.get("expressions") if isinstance(self.config.get("expressions"), dict) else {},
            fallback_expression=str(self.config.get("fallback_expression") or "normal"),
        )
        self.display = display if display is not None else _build_display(self.config)
        self.last_result: PngRenderResult | None = None
        self.last_error: str | None = None

    def start(self) -> None:
        if self.display is not None and hasattr(self.display, "start"):
            self.display.start()

    def stop(self) -> None:
        if self.display is not None and hasattr(self.display, "stop"):
            self.display.stop()

    def render(self, plan: AvatarPlan) -> PngRenderResult:
        if not isinstance(plan, AvatarPlan):
            raise TypeError("plan must be an AvatarPlan")
        if not plan.enabled:
            if self.display is not None and hasattr(self.display, "hide"):
                self.display.hide()
            self.last_result = PngRenderResult(
                expression="",
                image_path=None,
                display_text=plan.display_text,
                duration_ms=plan.duration_ms,
            )
            return self.last_result

        result = self.resolver.resolve(plan.expression)
        result.display_text = plan.display_text
        result.duration_ms = plan.duration_ms
        self.last_result = result
        if self.display is not None and hasattr(self.display, "show_image"):
            self.display.show_image(Path(result.image_path), plan)
        return result


class TkinterPngDisplay:
    def __init__(self, config: dict[str, Any] | None = None) -> None:
        self.config = config or {}
        window_config = self.config.get("window") if isinstance(self.config.get("window"), dict) else {}
        self.x = _int_config(window_config.get("x"), 80)
        self.y = _int_config(window_config.get("y"), 80)
        self.title = str(window_config.get("title") or "Shion Avatar")
        self.background = str(window_config.get("transparent_color") or "#ff00ff")
        self.transparent_background = _bool_config(window_config.get("transparent_background"), True)
        self.max_width = _positive_int_config(window_config.get("max_width"), 420)
        self.max_height = _positive_int_config(window_config.get("max_height"), 720)
        self.scale = _positive_float_config(window_config.get("scale"), 1.0)
        self.draggable = _bool_config(window_config.get("draggable"), True)
        self.click_through = _bool_config(window_config.get("click_through"), True)
        self.drag_modifier = _drag_modifier(window_config.get("drag_modifier"), "shift")
        self._commands: queue.Queue[tuple[str, Any]] = queue.Queue()
        self._thread: threading.Thread | None = None
        self._root: Any | None = None
        self._image_ref: Any | None = None
        self._drag_state: dict[str, int] | None = None
        self._global_drag_state: dict[str, int] | None = None
        self._window_width = 0
        self._window_height = 0
        self._win_pointer = _WindowsPointerState.create()
        self._ready = threading.Event()
        self.last_error: str | None = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._ready.clear()
        self._thread = threading.Thread(target=self._run, name="avatar-png-display", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=2.0)

    def stop(self) -> None:
        self._commands.put(("stop", None))

    def show_image(self, image_path: Path, plan: AvatarPlan) -> None:
        self.start()
        self._commands.put(("show", {"image_path": str(image_path), "plan": plan}))

    def hide(self) -> None:
        self._commands.put(("hide", None))

    def _run(self) -> None:
        try:
            import tkinter as tk

            root = tk.Tk()
            self._root = root
            root.title(self.title)
            root.overrideredirect(True)
            root.attributes("-topmost", True)
            root.attributes("-alpha", 1.0)
            root.configure(background=self.background)
            label = tk.Label(root, bd=0, highlightthickness=0, background=self.background)
            label.pack()
            self._apply_visual_transparency(root)
            root.geometry(f"+{self.x}+{self.y}")
            self._bind_drag(root, label)
            self._apply_click_through(root, self.click_through)
            self._ready.set()

            def drain() -> None:
                while True:
                    try:
                        command, payload = self._commands.get_nowait()
                    except queue.Empty:
                        break
                    if command == "stop":
                        root.quit()
                        return
                    if command == "hide":
                        root.withdraw()
                        continue
                    if command == "show":
                        self._show(root, label, payload["image_path"])
                root.after(50, drain)

            self._poll_global_drag(root)
            root.after(50, drain)
            root.mainloop()
        except Exception as error:
            self.last_error = str(error)
            self._ready.set()

    def _show(self, root: Any, label: Any, image_path: str) -> None:
        try:
            image = self._load_image(image_path, master=label)
            self._image_ref = image
            label.configure(image=image)
            root.geometry(f"+{self.x}+{self.y}")
            root.deiconify()
            root.lift()
            root.update_idletasks()
            self._window_width = max(1, int(root.winfo_width()))
            self._window_height = max(1, int(root.winfo_height()))
            self._apply_click_through(root, self.click_through)
        except Exception as error:
            self.last_error = str(error)

    def _load_image(self, image_path: str, *, master: Any | None = None) -> Any:
        try:
            from PIL import Image, ImageTk

            with Image.open(image_path) as source:
                source = source.convert("RGBA")
                source.load()
                width, height = _fit_image_size(
                    source.width,
                    source.height,
                    max_width=self.max_width,
                    max_height=self.max_height,
                    scale=self.scale,
                )
                if (width, height) != (source.width, source.height):
                    resample = getattr(getattr(Image, "Resampling", Image), "LANCZOS")
                    source = source.resize((width, height), resample)
                flattened = _flatten_rgba_for_colorkey(source, self.background)
                return ImageTk.PhotoImage(flattened, master=master)
        except ImportError:
            import tkinter as tk

            image = tk.PhotoImage(file=image_path, master=master)
            factor = _subsample_factor(
                image.width(),
                image.height(),
                max_width=self.max_width,
                max_height=self.max_height,
                scale=self.scale,
            )
            return image.subsample(factor, factor) if factor > 1 else image

    def _bind_drag(self, root: Any, label: Any) -> None:
        if not self.draggable:
            return
        for target in (root, label):
            target.bind("<ButtonPress-1>", lambda event, root=root: self._begin_drag(root, event))
            target.bind("<B1-Motion>", lambda event, root=root: self._drag_to(root, event))
            target.bind("<ButtonRelease-1>", lambda event, root=root: self._end_drag(root, event))

    def _begin_drag(self, root: Any, event: Any) -> None:
        if self.click_through:
            return
        self._drag_state = {
            "pointer_x": int(event.x_root),
            "pointer_y": int(event.y_root),
            "window_x": self.x,
            "window_y": self.y,
        }
        self._apply_click_through(root, False)

    def _drag_to(self, root: Any, event: Any) -> None:
        if self._drag_state is None:
            return
        dx = int(event.x_root) - self._drag_state["pointer_x"]
        dy = int(event.y_root) - self._drag_state["pointer_y"]
        self._move(root, self._drag_state["window_x"] + dx, self._drag_state["window_y"] + dy)

    def _end_drag(self, root: Any, _event: Any) -> None:
        self._drag_state = None
        self._apply_click_through(root, self.click_through)

    def _poll_global_drag(self, root: Any) -> None:
        try:
            if self.click_through and self.draggable and self._win_pointer is not None:
                self._update_global_drag(root)
        finally:
            try:
                root.after(16, lambda: self._poll_global_drag(root))
            except Exception:
                pass

    def _update_global_drag(self, root: Any) -> None:
        if self._win_pointer is None:
            return
        pointer = self._win_pointer.position()
        left_down = self._win_pointer.is_left_down()
        modifier_down = self._win_pointer.is_modifier_down(self.drag_modifier)
        if self._global_drag_state is not None:
            if not left_down:
                self._global_drag_state = None
                self._apply_click_through(root, self.click_through)
                return
            dx = pointer[0] - self._global_drag_state["pointer_x"]
            dy = pointer[1] - self._global_drag_state["pointer_y"]
            self._move(root, self._global_drag_state["window_x"] + dx, self._global_drag_state["window_y"] + dy)
            return
        if not left_down or not modifier_down:
            return
        if not _point_inside(pointer[0], pointer[1], self.x, self.y, self._window_width, self._window_height):
            return
        self._global_drag_state = {
            "pointer_x": pointer[0],
            "pointer_y": pointer[1],
            "window_x": self.x,
            "window_y": self.y,
        }
        self._apply_click_through(root, False)

    def _move(self, root: Any, x: int, y: int) -> None:
        self.x = int(x)
        self.y = int(y)
        root.geometry(f"+{self.x}+{self.y}")

    def _apply_visual_transparency(self, root: Any) -> None:
        if not self.transparent_background:
            return
        try:
            root.attributes("-transparentcolor", self.background)
        except Exception as error:
            self.last_error = str(error)

    def _apply_click_through(self, root: Any, enabled: bool) -> None:
        if not sys.platform.startswith("win"):
            return
        try:
            import ctypes

            hwnd = int(root.winfo_id())
            gwl_exstyle = -20
            ws_ex_transparent = 0x00000020
            swp_nomove = 0x0002
            swp_nosize = 0x0001
            swp_nozorder = 0x0004
            swp_framechanged = 0x0020
            user32 = ctypes.windll.user32
            style = user32.GetWindowLongW(hwnd, gwl_exstyle)
            if enabled:
                style |= ws_ex_transparent
            else:
                style &= ~ws_ex_transparent
            user32.SetWindowLongW(hwnd, gwl_exstyle, style)
            user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, swp_nomove | swp_nosize | swp_nozorder | swp_framechanged)
        except Exception as error:
            self.last_error = str(error)


def _build_display(config: dict[str, Any]) -> TkinterPngDisplay | None:
    if config.get("desktop_window") is False:
        return None
    return TkinterPngDisplay(config)


class _WindowsPointerState:
    MODIFIERS = {
        "none": None,
        "shift": 0x10,
        "ctrl": 0x11,
        "control": 0x11,
        "alt": 0x12,
    }

    def __init__(self, user32: Any, point_type: Any) -> None:
        self._user32 = user32
        self._point_type = point_type

    @classmethod
    def create(cls) -> "_WindowsPointerState | None":
        if not sys.platform.startswith("win"):
            return None
        try:
            import ctypes
            from ctypes import wintypes

            return cls(ctypes.windll.user32, wintypes.POINT)
        except Exception:
            return None

    def position(self) -> tuple[int, int]:
        point = self._point_type()
        self._user32.GetCursorPos(ctypes_byref(point))
        return int(point.x), int(point.y)

    def is_left_down(self) -> bool:
        return bool(self._user32.GetAsyncKeyState(0x01) & 0x8000)

    def is_modifier_down(self, modifier: str) -> bool:
        key = self.MODIFIERS.get(modifier)
        if key is None:
            return True
        return bool(self._user32.GetAsyncKeyState(key) & 0x8000)


def _normalize_expression_map(expressions: dict[str, str]) -> dict[str, str]:
    normalized: dict[str, str] = {}
    for key, value in expressions.items():
        if isinstance(key, str) and isinstance(value, str) and key.strip() and value.strip():
            normalized[_safe_name(key, default="normal")] = value.strip()
    return normalized


def _resolve_project_path(path: str | Path) -> Path:
    raw_path = Path(path)
    return raw_path if raw_path.is_absolute() else PROJECT_ROOT / raw_path


def _ensure_inside(path: Path, root: Path) -> None:
    try:
        path.relative_to(root.resolve())
    except ValueError as error:
        raise ValueError(f"expression path must stay inside {root}") from error


def _safe_name(value: str, *, default: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "_", value.strip().lower()).strip("_")
    return cleaned or default


def _flatten_rgba_for_colorkey(image: Any, background: str) -> Any:
    from PIL import Image

    source = image.convert("RGBA")
    flattened = Image.new("RGB", source.size, background)
    flattened.paste(source, mask=source.getchannel("A"))
    return flattened


def _fit_image_size(
    width: int,
    height: int,
    *,
    max_width: int,
    max_height: int,
    scale: float,
) -> tuple[int, int]:
    scaled_width = max(1, int(round(width * scale)))
    scaled_height = max(1, int(round(height * scale)))
    limit = 1.0
    if max_width > 0:
        limit = min(limit, max_width / scaled_width)
    if max_height > 0:
        limit = min(limit, max_height / scaled_height)
    if limit < 1.0:
        scaled_width = max(1, int(round(scaled_width * limit)))
        scaled_height = max(1, int(round(scaled_height * limit)))
    return scaled_width, scaled_height


def _subsample_factor(width: int, height: int, *, max_width: int, max_height: int, scale: float) -> int:
    target_width, target_height = _fit_image_size(
        width,
        height,
        max_width=max_width,
        max_height=max_height,
        scale=scale,
    )
    return max(1, ceil(max(width / target_width, height / target_height)))


def _point_inside(point_x: int, point_y: int, x: int, y: int, width: int, height: int) -> bool:
    return x <= point_x <= x + max(0, width) and y <= point_y <= y + max(0, height)


def _int_config(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _positive_int_config(value: Any, default: int) -> int:
    parsed = _int_config(value, default)
    return parsed if parsed > 0 else default


def _positive_float_config(value: Any, default: float) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return default
    return parsed if parsed > 0 and isfinite(parsed) else default


def _bool_config(value: Any, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    return default


def _drag_modifier(value: Any, default: str) -> str:
    if not isinstance(value, str):
        return default
    normalized = value.strip().lower()
    if normalized in _WindowsPointerState.MODIFIERS:
        return normalized
    return default


def ctypes_byref(value: Any) -> Any:
    import ctypes

    return ctypes.byref(value)
