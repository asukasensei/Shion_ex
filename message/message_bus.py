from __future__ import annotations

from collections import deque
from threading import Lock

from contracts.message import Message, validate_message


class MessageBus:
    def __init__(self) -> None:
        self._queue: deque[Message] = deque()
        self._lock = Lock()

    def push(self, message: Message) -> None:
        validate_message(message)
        with self._lock:
            self._queue.append(message)

    def pop(self) -> Message | None:
        with self._lock:
            if not self._queue:
                return None
            return self._queue.popleft()

    def peek(self) -> Message | None:
        with self._lock:
            if not self._queue:
                return None
            return self._queue[0]

    def size(self) -> int:
        with self._lock:
            return len(self._queue)

    def is_empty(self) -> bool:
        return self.size() == 0
