from __future__ import annotations

from pathlib import Path
from typing import Any

from contracts.response import new_agent_response
from contracts.state import MessageState
from event.event_bus import EventBus
from message.message_bus import MessageBus
from message.message_post import MessagePoster
from runtime.app_context import AppContext
from runtime.dispatcher import MessageDispatcher
from runtime.protocols import (
    BehaviourPlannerProtocol,
    ConfigProtocol,
    MainAgentProtocol,
    ModelRegistryProtocol,
    StateBuilderProtocol,
    StorageRegistry,
)
from runtime.task_worker import TaskWorker
from runtime.trace import TraceLogger
from task.task_bus import TaskBus


class StubConfig:
    def __init__(self) -> None:
        self.data: dict[str, Any] = {}

    def load(self) -> None:
        return None

    def get_channel(self, channel_id: str) -> dict[str, Any]:
        return {"channel_id": channel_id, "mode": "stub"}


class StubModelRegistry:
    pass


class StubMainAgent:
    def handle(self, state: MessageState):
        text = state.current_message.content.text
        return new_agent_response(
            trace_id=state.trace_id,
            final_text=f"[stub] received: {text}",
            raw_model_output={"stub": True},
        )

    def handle_task_result(self, message):
        return new_agent_response(
            trace_id=message.trace_id,
            final_text=message.content.text,
            raw_model_output={"stub": True, "task_result": True},
        )


class StubBehaviourPlanner:
    def plan(self, response):
        return None


def bootstrap_app(
    *,
    config: ConfigProtocol | None = None,
    model_registry: ModelRegistryProtocol | None = None,
    storage: StorageRegistry | None = None,
    main_agent: MainAgentProtocol | None = None,
    message_poster: MessagePoster | None = None,
    behaviour_planner: BehaviourPlannerProtocol | None = None,
    state_builder: StateBuilderProtocol | None = None,
    subagent: Any | None = None,
    message_dispatcher: Any | None = None,
    task_worker: Any | None = None,
    background_worker: Any | None = None,
    tool_registry: Any | None = None,
    avatar_server: Any | None = None,
    voice_generator: Any | None = None,
    echo_trace: bool = False,
) -> AppContext:
    config_instance = config or init_config()
    message_bus, event_bus, task_bus = init_buses(config_instance)
    logger = TraceLogger(echo=echo_trace)
    model_registry_instance = model_registry or init_models(config_instance)
    storage_registry = storage or init_storage(config_instance)
    file_store = storage_registry.get("file_store") if hasattr(storage_registry, "get") else None
    recent_storage = storage_registry.get("recent_storage") if hasattr(storage_registry, "get") else None
    memory_api = storage_registry.get("memory_api") if hasattr(storage_registry, "get") else None
    diary_api = storage_registry.get("diary_api") if hasattr(storage_registry, "get") else None
    favorability_api = storage_registry.get("favorability_api") if hasattr(storage_registry, "get") else None
    tool_registry_instance = tool_registry or init_tools(config_instance, file_store)
    main_agent_instance = main_agent or init_main_agent(config_instance, model_registry_instance)
    subagent_instance = subagent or init_subagent(model_registry_instance, tool_registry_instance)
    planner_instance = behaviour_planner or init_behaviour_planner(config_instance)
    state_builder_instance = state_builder or init_state_builder(
        recent_storage=recent_storage,
        memory_api=memory_api,
        diary_api=diary_api,
        favorability_api=favorability_api,
    )
    context = AppContext(
        config=config_instance,
        message_bus=message_bus,
        event_bus=event_bus,
        task_bus=task_bus,
        model_registry=model_registry_instance,
        storage=storage_registry,
        logger=logger,
        main_agent=main_agent_instance,
        message_poster=message_poster or MessagePoster(),
        subagent=subagent_instance,
        message_dispatcher=message_dispatcher,
        behaviour_planner=planner_instance,
        state_builder=state_builder_instance,
        file_store=file_store,
        recent_storage=recent_storage,
        memory_api=memory_api,
        diary_api=diary_api,
        favorability_api=favorability_api,
        tool_registry=tool_registry_instance,
        avatar_server=avatar_server or init_avatar_server(config_instance),
        voice_generator=voice_generator or init_voice_generator(model_registry_instance),
        runtime_meta={"bootstrap": "integrated"},
    )
    context.message_dispatcher = message_dispatcher or MessageDispatcher(context)
    context.task_worker = task_worker or TaskWorker(context)
    context.background_worker = background_worker or init_background_worker(context)
    return context


def init_config() -> ConfigProtocol:
    try:
        from config.config import Config
    except ModuleNotFoundError:
        return StubConfig()

    config = Config()
    if hasattr(config, "load"):
        config.load()
    return config


def init_buses(config: ConfigProtocol) -> tuple[MessageBus, EventBus, TaskBus]:
    return MessageBus(), EventBus(), TaskBus()


def init_models(config: ConfigProtocol) -> ModelRegistryProtocol:
    try:
        from model_use.model import ModelRegistry
    except ModuleNotFoundError:
        return StubModelRegistry()

    return ModelRegistry(config)


def init_storage(config: ConfigProtocol) -> StorageRegistry:
    registry = StorageRegistry()
    try:
        from diary.diary import DiaryApi
        from favorability.favorability import FavorabilityApi
        from memory.api_layer import MemoryApi
        from memory.recent_storage.recent_store import RecentStorageApi
        from storage_client.file_store import FileStore
    except ModuleNotFoundError:
        return registry

    file_store = FileStore()
    root = _storage_root(config)
    recent_storage = RecentStorageApi(store=file_store, root=root / "recent")
    memory_api = MemoryApi(store=file_store, path=root / "memory" / "memories.json")
    diary_api = DiaryApi(store=file_store, root=root / "diary")
    favorability_api = FavorabilityApi(store=file_store, root=root / "favorability")
    registry.register("file_store", file_store)
    registry.register("recent_storage", recent_storage)
    registry.register("memory_api", memory_api)
    registry.register("diary_api", diary_api)
    registry.register("favorability_api", favorability_api)
    return registry


def init_tools(config: ConfigProtocol, file_store: Any | None = None) -> Any | None:
    try:
        from tools.base_tool.rw import ReadWriteTool
        from tools.base_tool.shell import ShellTool
        from tools.tool_registry import ToolRegistry
    except ModuleNotFoundError:
        return None

    registry = ToolRegistry()
    tools_config = _section(config, "get_storage").get("tools", {})
    if not tools_config:
        tools_config = getattr(config, "data", {}).get("tools", {}) if hasattr(config, "data") else {}
    writable_roots = tools_config.get("writable_roots") if isinstance(tools_config, dict) else None
    shell_config = tools_config.get("shell", {}) if isinstance(tools_config, dict) else {}
    try:
        registry.register("rw", ReadWriteTool(writable_roots=writable_roots, file_store=file_store))
    except Exception:
        pass
    try:
        registry.register(
            "shell",
            ShellTool(
                allowed_roots=writable_roots,
                timeout_max_s=int(shell_config.get("timeout_s") or 60) if isinstance(shell_config, dict) else 60,
                allow_dangerous=bool(shell_config.get("allow_dangerous")) if isinstance(shell_config, dict) else False,
            ),
        )
    except Exception:
        pass
    return registry


def init_main_agent(config: ConfigProtocol, model_registry: ModelRegistryProtocol) -> MainAgentProtocol:
    try:
        from agent.mainagent.mainagent import MainAgent
        from prompting.chat_compose import ChatPromptComposer
    except ModuleNotFoundError:
        return StubMainAgent()
    try:
        persona_text = _mainagent_prompt(config)
        prompt_composer = ChatPromptComposer(persona_text=persona_text or None)
        return MainAgent(llm_model=_safe_get_llm(model_registry), prompt_composer=prompt_composer)
    except Exception:
        return StubMainAgent()


def init_subagent(model_registry: ModelRegistryProtocol, tool_registry: Any | None = None) -> Any:
    try:
        from agent.subagent.subagent import SubAgent
        from agent.subagent.task_runner import TaskRunner
    except ModuleNotFoundError:
        return None
    llm_model = _safe_get_llm(model_registry)
    return SubAgent(runner=TaskRunner(tool_registry), tool_registry=tool_registry, llm_model=llm_model)


def init_state_builder(
    *,
    recent_storage: Any | None,
    memory_api: Any | None,
    diary_api: Any | None,
    favorability_api: Any | None,
) -> StateBuilderProtocol | None:
    try:
        from state.state_builder import StateBuilder
    except ModuleNotFoundError:
        return None
    return StateBuilder(
        recent_api=recent_storage,
        memory_api=memory_api,
        diary_api=diary_api,
        favorability_api=favorability_api,
        runtime_meta={"builder": "state.state_builder.StateBuilder"},
    )


def init_behaviour_planner(config: ConfigProtocol) -> BehaviourPlannerProtocol | None:
    try:
        from behaviour.generate_voice_avatar import BehaviourPlanner
    except ModuleNotFoundError:
        return StubBehaviourPlanner()
    return BehaviourPlanner(
        {
            "voice": _section(config, "get_tts"),
            "avatar": _section(config, "get_avatar"),
            "default_channel_id": "cli",
        }
    )


def init_background_worker(context: AppContext) -> Any | None:
    try:
        from background_worker.background_worker import BackgroundWorker
    except ModuleNotFoundError:
        return None
    return BackgroundWorker(
        context=context,
        event_bus=context.event_bus,
        message_bus=context.message_bus,
        recent_storage=context.recent_storage,
        memory_api=context.memory_api,
        diary_api=context.diary_api,
        favorability_api=context.favorability_api,
        store=context.file_store,
        config=context.config,
        model_registry=context.model_registry,
    )


def init_avatar_server(config: ConfigProtocol | None = None) -> Any | None:
    try:
        from avatar.web_server import AvatarServer
    except ModuleNotFoundError:
        return None
    return AvatarServer(config=_section(config, "get_avatar") if config is not None else {})


def init_voice_generator(model_registry: ModelRegistryProtocol) -> Any | None:
    try:
        from voice.generate_voice import VoiceGenerator
    except ModuleNotFoundError:
        return None
    tts_model = _safe_get_tts(model_registry)
    return VoiceGenerator(tts_model)


def _storage_root(config: ConfigProtocol) -> Path:
    storage_config = _section(config, "get_storage")
    root = storage_config.get("root") if isinstance(storage_config, dict) else None
    return Path(root or ".storage")


def _section(config: ConfigProtocol, method_name: str) -> dict[str, Any]:
    method = getattr(config, method_name, None)
    if not callable(method):
        return {}
    try:
        value = method()
    except Exception:
        return {}
    return value if isinstance(value, dict) else {}


def _safe_get_llm(model_registry: ModelRegistryProtocol) -> Any | None:
    getter = getattr(model_registry, "get_llm", None)
    if not callable(getter):
        return None
    try:
        return getter()
    except Exception:
        return None


def _safe_get_tts(model_registry: ModelRegistryProtocol) -> Any | None:
    getter = getattr(model_registry, "get_tts", None)
    if not callable(getter):
        return None
    try:
        return getter()
    except Exception:
        return None


def _mainagent_prompt(config: ConfigProtocol) -> str:
    getter = getattr(config, "get_mainagent_prompt", None)
    if not callable(getter):
        return ""
    try:
        text = getter()
    except Exception:
        return ""
    return text if isinstance(text, str) else ""
