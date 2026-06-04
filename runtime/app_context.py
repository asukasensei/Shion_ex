from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from event.event_bus import EventBus
from message.message_bus import MessageBus
from message.message_post import MessagePoster
from runtime.protocols import (
    BehaviourPlannerProtocol,
    ConfigProtocol,
    MainAgentProtocol,
    ModelRegistryProtocol,
    StateBuilderProtocol,
    StorageRegistry,
)
from runtime.trace import TraceLogger
from task.task_bus import TaskBus


@dataclass
class AppContext:
    config: ConfigProtocol
    message_bus: MessageBus
    event_bus: EventBus
    task_bus: TaskBus
    model_registry: ModelRegistryProtocol
    storage: StorageRegistry
    logger: TraceLogger
    main_agent: MainAgentProtocol
    message_poster: MessagePoster
    subagent: Any | None = None
    message_dispatcher: Any | None = None
    task_worker: Any | None = None
    background_worker: Any | None = None
    behaviour_planner: BehaviourPlannerProtocol | None = None
    state_builder: StateBuilderProtocol | None = None
    file_store: Any | None = None
    recent_storage: Any | None = None
    memory_api: Any | None = None
    diary_api: Any | None = None
    favorability_api: Any | None = None
    tool_registry: Any | None = None
    avatar_server: Any | None = None
    voice_generator: Any | None = None
    runtime_meta: dict[str, Any] = field(default_factory=dict)
