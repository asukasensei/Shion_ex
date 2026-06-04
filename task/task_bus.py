from __future__ import annotations

from collections import deque
from threading import Lock
from typing import Any

from contracts.errors import QueueStateError, ValidationError
from contracts.task import TaskRequest, validate_task_request


class TaskBus:
    def __init__(self) -> None:
        self._queue: deque[TaskRequest] = deque()
        self._running: dict[str, TaskRequest] = {}
        self._done: dict[str, TaskRequest] = {}
        self._failed: dict[str, dict[str, Any]] = {}
        self._lock = Lock()

    def push(self, task: TaskRequest) -> None:
        validate_task_request(task)
        with self._lock:
            self._queue.append(task)

    def pop(self) -> TaskRequest | None:
        with self._lock:
            if not self._queue:
                return None
            task = self._queue.popleft()
            self._running[task.task_id] = task
            return task

    def ack(self, task_id: str) -> None:
        with self._lock:
            task = self._running.pop(task_id, None)
            if task is None:
                raise QueueStateError(f"task is not running: {task_id}")
            self._done[task_id] = task

    def fail(self, task_id: str, error: dict[str, Any]) -> None:
        if not isinstance(error, dict):
            raise ValidationError("error must be a dict")
        with self._lock:
            task = self._running.pop(task_id, None)
            if task is None:
                raise QueueStateError(f"task is not running: {task_id}")
            self._failed[task_id] = {"task": task, "error": error}

    def size(self) -> int:
        with self._lock:
            return len(self._queue)
