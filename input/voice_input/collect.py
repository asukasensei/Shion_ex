from __future__ import annotations

from collections import deque
from collections.abc import Callable, Iterable


class VoiceCollector:
    def __init__(
        self,
        source: Callable[[], bytes | None] | Iterable[bytes] | None = None,
        *,
        min_bytes: int = 1,
    ) -> None:
        self._source = source
        self._queue: deque[bytes] = deque(source) if source is not None and not callable(source) else deque()
        self._running = False
        self.min_bytes = max(1, int(min_bytes or 1))

    def start(self) -> None:
        self._running = True

    def stop(self) -> None:
        self._running = False

    def collect_once(self) -> bytes | None:
        if not self._running:
            return None
        if callable(self._source):
            audio = self._source()
            return audio if isinstance(audio, bytes) else None
        if self._queue:
            return self._queue.popleft()
        return None

    def should_dispatch(self, audio: bytes) -> bool:
        if not isinstance(audio, bytes):
            return False
        if len(audio) < self.min_bytes:
            return False
        return any(byte != 0 for byte in audio)

    def feed_mock_audio(self, audio: bytes) -> None:
        if not isinstance(audio, bytes):
            raise TypeError("audio must be bytes")
        self._queue.append(audio)

    @property
    def is_running(self) -> bool:
        return self._running
