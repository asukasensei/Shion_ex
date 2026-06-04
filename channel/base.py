from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from contracts.message import Message


class ChannelAdapter(ABC):
    channel_id: str = "base"

    def __init__(self) -> None:
        self._running = False

    def start(self) -> None:
        self._running = True

    def stop(self) -> None:
        self._running = False

    @abstractmethod
    def poll(self) -> list[Message]:
        raise NotImplementedError

    @abstractmethod
    def send(self, user_id: str, text: str, meta: dict[str, Any] | None = None) -> None:
        raise NotImplementedError

    @property
    def is_running(self) -> bool:
        return self._running
