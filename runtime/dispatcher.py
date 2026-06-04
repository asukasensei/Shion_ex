from __future__ import annotations

import threading
import time
from datetime import datetime, timezone

from contracts.errors import DispatchError
from contracts.message import Message, validate_message
from contracts.presentation import AvatarPlan, PresentationPlan
from contracts.response import AgentResponse, validate_agent_response
from contracts.state import MessageState
from event.event_factory import background_message, favorability_update, memory_extract, session_write
from runtime.app_context import AppContext

try:
    from agent.mainagent.handle_final_text import split_final_text
except ModuleNotFoundError:
    split_final_text = None


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class MessageDispatcher:
    def __init__(self, context: AppContext, *, poll_interval_s: float = 0.05) -> None:
        self.context = context
        self.poll_interval_s = poll_interval_s
        self._running = threading.Event()
        self._thread: threading.Thread | None = None
        self.last_error: Exception | None = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._running.set()
        self._thread = threading.Thread(target=self._run_loop, name="shion-message-dispatcher", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running.clear()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def drain(self, *, max_messages: int | None = None) -> int:
        count = 0
        while max_messages is None or count < max_messages:
            if not self.dispatch_once():
                break
            count += 1
        return count

    def dispatch_once(self) -> bool:
        message = self.context.message_bus.pop()
        if message is None:
            return False
        self.context.logger.start_span(message.trace_id, "message.dispatch")
        try:
            self.dispatch_message(message)
            self.context.logger.end_span(message.trace_id, "message.dispatch")
        except Exception as error:
            self.last_error = error
            self.context.logger.log_error(message.trace_id, error, {"message_id": message.message_id})
            self.context.logger.end_span(message.trace_id, "message.dispatch", {"failed": True})
            raise
        return True

    def dispatch_message(self, message: Message) -> None:
        validate_message(message)
        if message.target == "agent" and message.type != "task_result":
            self._post_busy_avatar_plan(message)
            state = self._build_state(message)
            response = self.context.main_agent.handle(state)
            self._handle_agent_response(message, response)
            return
        if message.target == "agent" and message.type == "task_result":
            response = self.context.main_agent.handle_task_result(message)
            if response is not None:
                self._handle_agent_response(message, response)
            return
        if message.target == "user":
            self.context.message_poster.post_message(message)
            return
        if message.target == "background":
            self.context.event_bus.push(background_message(message))
            return
        raise DispatchError(f"unsupported message target: {message.target}")

    def _build_state(self, message: Message) -> MessageState:
        if self.context.state_builder is not None:
            return self.context.state_builder.build(message)
        return MessageState(
            trace_id=message.trace_id,
            user_id=message.user_id,
            channel_id=message.channel_id,
            session_id=message.session_id,
            current_message=message,
            section=[],
            recent=[],
            related_memory=[],
            diary=None,
            intent=None,
            favorability={},
            media=message.content.media,
            time_now=_now_iso(),
            runtime_meta={"builder": "runtime.dispatcher.default"},
        )

    def _handle_agent_response(self, message: Message, response: AgentResponse) -> None:
        validate_agent_response(response)
        self.context.runtime_meta["last_agent_response"] = response
        self.context.message_poster.post_text(
            channel_id=message.channel_id,
            user_id=message.user_id,
            text=response.final_text,
            meta={
                "trace_id": response.trace_id,
                "message_id": response.message_id,
            },
        )
        presentation_plan = self._build_presentation_plan(message, response)
        self.context.runtime_meta["last_presentation_plan"] = presentation_plan
        self._run_presentation_plan(message, presentation_plan)
        self.context.event_bus.push(session_write(message, response))
        self.context.event_bus.push(memory_extract(message, response))
        self.context.event_bus.push(favorability_update(message, response))
        if response.task_request is not None:
            self.context.task_bus.push(response.task_request)

    def _build_presentation_plan(self, message: Message, response: AgentResponse):
        if self.context.behaviour_planner is None:
            return None
        try:
            chunks = split_final_text(response.final_text) if split_final_text is not None else []
            planner = self.context.behaviour_planner
            build_plan = getattr(planner, "build_plan", None)
            if callable(build_plan):
                return build_plan(response, chunks, message.channel_id)
            plan = getattr(planner, "plan", None)
            if callable(plan):
                try:
                    return plan(response, chunks, message.channel_id)
                except TypeError:
                    return plan(response)
        except Exception as error:
            self._record_presentation_error(message.trace_id, "presentation.plan", error)
        return None

    def _run_presentation_plan(self, message: Message, plan: PresentationPlan | None) -> None:
        if plan is None:
            return
        thread = threading.Thread(
            target=self._execute_presentation_plan,
            args=(message, plan),
            name=f"shion-presentation-{message.trace_id}",
            daemon=True,
        )
        self.context.runtime_meta["last_presentation_thread"] = thread
        thread.start()

    def _execute_presentation_plan(self, message: Message, plan: PresentationPlan) -> None:
        server = self.context.avatar_server
        if server is not None:
            try:
                server.post_avatar_plan(plan.avatar)
            except Exception as error:
                self._record_presentation_error(message.trace_id, "presentation.avatar", error)
        generator = self.context.voice_generator
        if generator is not None:
            try:
                generate_and_play = getattr(generator, "generate_and_play", None)
                if callable(generate_and_play):
                    generate_and_play(plan.voice)
                else:
                    audio_paths = generator.generate(plan.voice)
                    generator.play(audio_paths)
            except Exception as error:
                self._record_presentation_error(message.trace_id, "presentation.voice", error)

    def _post_busy_avatar_plan(self, message: Message) -> None:
        if not self._avatar_enabled():
            return
        server = self.context.avatar_server
        if server is None or not hasattr(server, "post_avatar_plan"):
            return
        running = getattr(server, "is_running", None)
        if running is False:
            return
        plan = AvatarPlan(
            enabled=True,
            expression="serious",
            motion="think",
            display_text="",
            duration_ms=None,
        )
        self.context.runtime_meta["last_busy_avatar_plan"] = plan
        try:
            server.post_avatar_plan(plan)
        except Exception as error:
            self._record_presentation_error(message.trace_id, "presentation.avatar.busy", error)

    def _avatar_enabled(self) -> bool:
        getter = getattr(self.context.config, "get_avatar", None)
        if not callable(getter):
            return True
        try:
            config = getter()
        except Exception:
            return True
        if not isinstance(config, dict):
            return True
        return config.get("enabled") is not False

    def _record_presentation_error(self, trace_id: str, stage: str, error: Exception) -> None:
        record = {
            "stage": stage,
            "error": str(error),
            "error_type": type(error).__name__,
        }
        self.context.runtime_meta.setdefault("presentation_errors", []).append(record)
        self.context.logger.log_error(trace_id, error, {"stage": stage})

    def _run_loop(self) -> None:
        while self._running.is_set():
            try:
                consumed = self.dispatch_once()
            except Exception:
                consumed = False
            if not consumed:
                time.sleep(self.poll_interval_s)
