from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

from contracts.message import Message
from contracts.presentation import PresentationPlan
from contracts.response import AgentResponse
from contracts.state import MessageState


class ConfigProtocol(Protocol):
    def get_channel(self, channel_id: str) -> dict[str, Any]: ...


class ModelRegistryProtocol(Protocol):
    pass


@dataclass
class StorageRegistry:
    stores: dict[str, Any] = field(default_factory=dict)

    def get(self, name: str) -> Any | None:
        return self.stores.get(name)

    def register(self, name: str, store: Any) -> None:
        self.stores[name] = store


class StateBuilderProtocol(Protocol):
    def build(self, message: Message) -> MessageState: ...


class MainAgentProtocol(Protocol):
    def handle(self, state: MessageState) -> AgentResponse: ...

    def handle_task_result(self, message: Message) -> AgentResponse | None: ...


class BehaviourPlannerProtocol(Protocol):
    def plan(self, response: AgentResponse) -> PresentationPlan | None: ...
