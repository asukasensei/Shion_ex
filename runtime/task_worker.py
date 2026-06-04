from __future__ import annotations

import threading
import time
from typing import Any

from agent.subagent.task_log import build_task_log_payload
from contracts.event import new_event
from message.message_factory import from_task_result
from runtime.app_context import AppContext


class TaskWorker:
    def __init__(self, context: AppContext, *, poll_interval_s: float = 0.25) -> None:
        self.context = context
        self.poll_interval_s = poll_interval_s
        self._running = threading.Event()
        self._thread: threading.Thread | None = None
        self.last_error: Exception | None = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._running.set()
        self._thread = threading.Thread(target=self._run_loop, name="shion-task-worker", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running.clear()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None

    def tick(self) -> bool:
        return self.consume_task_once()

    def consume_task_once(self) -> bool:
        task = self.context.task_bus.pop()
        if task is None:
            return False
        try:
            result = self.context.subagent.handle(task)
            self.context.task_bus.ack(task.task_id)
            if task.return_policy == "message_bus":
                self.context.message_bus.push(from_task_result(result))
            self.context.event_bus.push(
                new_event(
                    type="task_log_write",
                    trace_id=task.trace_id,
                    source="task_worker",
                    priority="normal",
                    payload=build_task_log_payload(task, result),
                )
            )
        except Exception as error:
            self.last_error = error
            self.context.logger.log_error(
                getattr(task, "trace_id", "trace_unknown") or "trace_unknown",
                error,
                {"task_id": getattr(task, "task_id", "")},
            )
            try:
                self.context.task_bus.fail(
                    task.task_id,
                    {"type": type(error).__name__, "message": str(error)},
                )
            except Exception:
                pass
        return True

    def _run_loop(self) -> None:
        while self._running.is_set():
            self.tick()
            time.sleep(self.poll_interval_s)
