from __future__ import annotations

import json
import os
import tempfile
import threading
import time
from pathlib import Path
from typing import Any


class FileLock:
    _guard = threading.Lock()
    _locks: dict[Path, threading.RLock] = {}
    _local = threading.local()

    def __init__(self, path: Path, *, timeout_s: float = 10.0) -> None:
        self.path = path
        self.lock_path = path.with_name(f"{path.name}.lock")
        self.timeout_s = timeout_s
        self._process_lock: threading.RLock | None = None
        self._handle = None
        self._owns_file_lock = False

    def __enter__(self) -> FileLock:
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        with self._guard:
            self._process_lock = self._locks.setdefault(self.lock_path, threading.RLock())
        self._process_lock.acquire()

        counts = self._owned_counts()
        if counts.get(self.lock_path, 0) > 0:
            counts[self.lock_path] += 1
            return self

        self._handle = self.lock_path.open("a+b")
        self._acquire_file_lock()
        counts[self.lock_path] = 1
        self._owns_file_lock = True
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        counts = self._owned_counts()
        current = counts.get(self.lock_path, 0)
        if current <= 1:
            counts.pop(self.lock_path, None)
            if self._owns_file_lock:
                self._release_file_lock()
            if self._handle is not None:
                self._handle.close()
                self._handle = None
        else:
            counts[self.lock_path] = current - 1

        if self._process_lock is not None:
            self._process_lock.release()

    def _owned_counts(self) -> dict[Path, int]:
        if not hasattr(self._local, "counts"):
            self._local.counts = {}
        return self._local.counts

    def _acquire_file_lock(self) -> None:
        if os.name == "nt":
            import msvcrt

            deadline = time.monotonic() + self.timeout_s
            while True:
                try:
                    self._handle.seek(0)
                    msvcrt.locking(self._handle.fileno(), msvcrt.LK_NBLCK, 1)
                    return
                except OSError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError(f"timed out acquiring file lock: {self.lock_path}")
                    time.sleep(0.05)
        else:
            import fcntl

            fcntl.flock(self._handle.fileno(), fcntl.LOCK_EX)

    def _release_file_lock(self) -> None:
        if self._handle is None:
            return
        if os.name == "nt":
            import msvcrt

            self._handle.seek(0)
            msvcrt.locking(self._handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(self._handle.fileno(), fcntl.LOCK_UN)


class FileStore:
    _replace_support_by_dir: dict[Path, bool] = {}

    def __init__(self, base_dir: str | Path | None = None, *, encoding: str = "utf-8") -> None:
        self.base_dir = Path(base_dir).resolve() if base_dir is not None else None
        self.encoding = encoding

    def read_json(self, path: str, default: object | None = None) -> object:
        resolved = self._resolve(path)
        with self.acquire_lock(str(resolved)):
            if not resolved.exists():
                return default
            text = resolved.read_text(encoding=self.encoding)
            if not text.strip():
                return default
            return json.loads(text)

    def atomic_write_json(self, path: str, data: object) -> None:
        resolved = self._resolve(path)
        with self.acquire_lock(str(resolved)):
            self._atomic_write_text(
                resolved,
                json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            )

    def append_jsonl(self, path: str, record: dict) -> None:
        if not isinstance(record, dict):
            raise TypeError("jsonl record must be a dict")
        resolved = self._resolve(path)
        with self.acquire_lock(str(resolved)):
            resolved.parent.mkdir(parents=True, exist_ok=True)
            with resolved.open("a", encoding=self.encoding, newline="\n") as handle:
                handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True))
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())

    def read_text(self, path: str, default: str | None = None) -> str | None:
        resolved = self._resolve(path)
        with self.acquire_lock(str(resolved)):
            if not resolved.exists():
                return default
            return resolved.read_text(encoding=self.encoding)

    def atomic_write_text(self, path: str, text: str) -> None:
        if not isinstance(text, str):
            raise TypeError("text must be a string")
        resolved = self._resolve(path)
        with self.acquire_lock(str(resolved)):
            self._atomic_write_text(resolved, text)

    def acquire_lock(self, path: str) -> object:
        return FileLock(self._resolve(path))

    def _resolve(self, path: str | Path) -> Path:
        candidate = Path(path)
        if self.base_dir is not None and not candidate.is_absolute():
            candidate = self.base_dir / candidate
        return candidate.resolve()

    def _atomic_write_text(self, path: Path, text: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        if self._replace_support_by_dir.get(path.parent) is False:
            self._direct_write_text(path, text)
            return

        fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding=self.encoding, newline="\n") as handle:
                handle.write(text)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, path)
            self._replace_support_by_dir[path.parent] = True
        except PermissionError:
            self._replace_support_by_dir[path.parent] = False
            self._direct_write_text(path, text)
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
        except Exception:
            try:
                tmp_path.unlink(missing_ok=True)
            finally:
                raise

    def _direct_write_text(self, path: Path, text: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding=self.encoding, newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
