from __future__ import annotations

import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[2]


DANGEROUS_PATTERNS = (
    r"\brm\b",
    r"\bremove-item\b",
    r"\bdel\b",
    r"\berase\b",
    r"\brmdir\b",
    r"\brd\b",
    r"\bformat\b",
    r"\bshutdown\b",
    r"\brestart-computer\b",
    r"\bgit\s+reset\b",
    r"\bgit\s+clean\b",
    r"\bset-executionpolicy\b",
)


class ShellTool:
    name = "shell"
    description = "Run a bounded shell command in the configured workspace."
    actions = ["run"]
    high_risk = True

    def __init__(
        self,
        cwd: str | Path | None = None,
        allowed_roots: list[str | Path] | None = None,
        timeout_max_s: int = 60,
        allow_dangerous: bool = False,
    ) -> None:
        self.cwd = _resolve_root(cwd or PROJECT_ROOT)
        self.allowed_roots = [_resolve_root(root) for root in (allowed_roots or [PROJECT_ROOT])]
        self.timeout_max_s = max(1, int(timeout_max_s))
        self.allow_dangerous = allow_dangerous
        if not _is_under_any(self.cwd, self.allowed_roots):
            raise PermissionError(f"cwd is outside allowed roots: {self.cwd}")

    def run(self, command: str, timeout_s: int = 30) -> dict:
        started = time.perf_counter()
        if not isinstance(command, str) or not command.strip():
            raise ValueError("command must be a non-empty string")
        self._ensure_command_allowed(command)
        timeout = max(1, min(int(timeout_s or 30), self.timeout_max_s))
        argv = _shell_argv(command)
        try:
            completed = subprocess.run(
                argv,
                cwd=str(self.cwd),
                capture_output=True,
                text=True,
                timeout=timeout,
                encoding="utf-8",
                errors="replace",
            )
            return {
                "stdout": completed.stdout,
                "stderr": completed.stderr,
                "exit_code": completed.returncode,
                "elapsed_ms": int((time.perf_counter() - started) * 1000),
                "timed_out": False,
            }
        except subprocess.TimeoutExpired as error:
            stdout = error.stdout if isinstance(error.stdout, str) else ""
            stderr = error.stderr if isinstance(error.stderr, str) else ""
            return {
                "stdout": stdout,
                "stderr": stderr or f"command timed out after {timeout}s",
                "exit_code": None,
                "elapsed_ms": int((time.perf_counter() - started) * 1000),
                "timed_out": True,
            }

    def is_allowed(self, args: dict[str, Any]) -> bool | dict:
        command = str(args.get("command") or "")
        try:
            self._ensure_command_allowed(command)
        except Exception as error:
            return {"type": "permission_denied", "message": str(error)}
        return True

    def _ensure_command_allowed(self, command: str) -> None:
        if self.allow_dangerous:
            return
        lowered = command.lower()
        for pattern in DANGEROUS_PATTERNS:
            if re.search(pattern, lowered):
                raise PermissionError(f"command is blocked by shell permission policy: {pattern}")


def _shell_argv(command: str) -> list[str]:
    if os.name == "nt":
        return ["powershell", "-NoProfile", "-NonInteractive", "-Command", command]
    return ["/bin/sh", "-lc", command]


def _resolve_root(path: str | Path) -> Path:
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
