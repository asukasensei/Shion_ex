from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from storage_client.file_store import FileStore


PROJECT_ROOT = Path(__file__).resolve().parents[2]


class ReadWriteTool:
    name = "rw"
    description = "Read and write files inside configured workspace roots."
    actions = ["read", "write"]

    def __init__(
        self,
        readable_roots: list[str | Path] | None = None,
        writable_roots: list[str | Path] | None = None,
        file_store: FileStore | None = None,
    ) -> None:
        self.readable_roots = [_resolve_root(root) for root in (readable_roots or [PROJECT_ROOT])]
        self.writable_roots = [_resolve_root(root) for root in (writable_roots or [PROJECT_ROOT])]
        self.file_store = file_store or FileStore()

    def read(self, path: str) -> str:
        resolved = self._resolve_read_path(path)
        text = self.file_store.read_text(str(resolved), default="")
        return text or ""

    def write(self, path: str, content: str) -> dict:
        resolved = self._resolve_write_path(path)
        if not isinstance(content, str):
            raise TypeError("content must be a string")
        if resolved.suffix.lower() == ".json":
            parsed = json.loads(content)
            self.file_store.atomic_write_json(str(resolved), parsed)
        else:
            self.file_store.atomic_write_text(str(resolved), content)
        return {"path": str(resolved), "bytes": len(content.encode("utf-8"))}

    def run(self, action: str, path: str, content: str = "") -> dict:
        if action == "read":
            return {"text": self.read(path), "path": str(self._resolve_read_path(path))}
        if action == "write":
            return self.write(path, content)
        raise ValueError(f"unsupported rw action: {action}")

    def is_allowed(self, args: dict[str, Any]) -> bool | dict:
        action = str(args.get("action") or "read")
        path = str(args.get("path") or "")
        try:
            if action == "write":
                self._resolve_write_path(path)
            else:
                self._resolve_read_path(path)
        except Exception as error:
            return {"type": "permission_denied", "message": str(error)}
        return True

    def _resolve_read_path(self, path: str) -> Path:
        resolved = _resolve_path(path)
        if not _is_under_any(resolved, self.readable_roots):
            raise PermissionError(f"read path is outside allowed roots: {resolved}")
        return resolved

    def _resolve_write_path(self, path: str) -> Path:
        resolved = _resolve_path(path)
        if not _is_under_any(resolved, self.writable_roots):
            raise PermissionError(f"write path is outside allowed roots: {resolved}")
        return resolved


def _resolve_root(path: str | Path) -> Path:
    candidate = Path(path)
    if not candidate.is_absolute():
        candidate = PROJECT_ROOT / candidate
    return candidate.resolve()


def _resolve_path(path: str | Path) -> Path:
    candidate = Path(path)
    if not candidate.is_absolute():
        candidate = PROJECT_ROOT / candidate
    return candidate.resolve()


def _is_under_any(path: Path, roots: list[Path]) -> bool:
    return any(_is_relative_to(path, root) for root in roots)


def _is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False
