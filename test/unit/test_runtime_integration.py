import time
import unittest

from contracts.response import new_agent_response
from contracts.task import new_task_request
from message.message_factory import from_user_text
from message.message_post import MessagePoster
from runtime.bootstrap import bootstrap_app
from runtime.lifecycle import (
    shutdown,
    start_avatar_server,
    start_background_worker,
    start_message_dispatcher,
    start_task_worker,
)


class PersonaConfig:
    data = {}

    def load(self):
        return None

    def get_channel(self, channel_id):
        return {"channel_id": channel_id, "enabled": True}

    def get_storage(self):
        return {}

    def get_tts(self):
        return {"enabled": False}

    def get_avatar(self):
        return {"enabled": False}

    def get_mainagent_prompt(self):
        return "Injected persona from config/mainagent.md"


class AvatarEnabledConfig(PersonaConfig):
    def get_avatar(self):
        return {"enabled": True, "fallback_expression": "normal"}


class RecordingAvatarServer:
    def __init__(self):
        self.started = False
        self.stopped = False
        self.plans = []

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True

    def post_avatar_plan(self, plan):
        self.plans.append(plan)


class TaskAgent:
    def handle(self, state):
        return new_agent_response(
            trace_id=state.trace_id,
            final_text="accepted",
            is_task=True,
            task_request=new_task_request(
                trace_id=state.trace_id,
                parent_message_id=state.current_message.message_id,
                user_id=state.user_id,
                channel_id=state.channel_id,
                goal="finish without tools",
                input={"final_text": "done async"},
                tools_allowed=[],
                timeout_s=5,
            ),
        )

    def handle_task_result(self, message):
        return new_agent_response(trace_id=message.trace_id, final_text="integrated: " + message.content.text)


class RuntimeIntegrationTests(unittest.TestCase):
    def test_bootstrap_wires_real_runtime_dependencies(self):
        context = bootstrap_app()

        self.assertIsNotNone(context.main_agent)
        self.assertIsNotNone(context.subagent)
        self.assertIsNotNone(context.state_builder)
        self.assertIsNotNone(context.behaviour_planner)
        self.assertIsNotNone(context.background_worker)
        self.assertIsNotNone(context.task_worker)
        self.assertIsNotNone(context.message_dispatcher)
        self.assertIsNotNone(context.model_registry)

    def test_bootstrap_injects_configured_mainagent_prompt(self):
        context = bootstrap_app(config=PersonaConfig())

        self.assertIn("Injected persona", context.main_agent.prompt_composer.persona_text)

    def test_task_worker_runs_subagent_and_returns_task_result_message(self):
        context = bootstrap_app()
        task = new_task_request(
            trace_id="trace-runtime-task",
            parent_message_id="msg-parent",
            user_id="01",
            channel_id="cli",
            goal="finish without tools",
            input={"final_text": "done from worker"},
            tools_allowed=[],
            timeout_s=5,
        )

        context.task_bus.push(task)
        consumed = context.task_worker.consume_task_once()
        result_message = context.message_bus.pop()
        log_event = context.event_bus.pop(priority="normal")

        self.assertTrue(consumed)
        self.assertIsNotNone(result_message)
        self.assertEqual(result_message.type, "task_result")
        self.assertEqual(result_message.trace_id, "trace-runtime-task")
        self.assertIsNotNone(log_event)
        self.assertEqual(log_event.type, "task_log_write")

    def test_lifecycle_starts_and_stops_workers(self):
        context = bootstrap_app()

        start_message_dispatcher(context)
        start_background_worker(context)
        start_task_worker(context)

        self.assertTrue(context.message_dispatcher._thread.is_alive())
        self.assertTrue(context.background_worker._thread.is_alive())
        self.assertTrue(context.task_worker._thread.is_alive())

        shutdown(context)

        self.assertIsNone(context.message_dispatcher._thread)
        self.assertIsNone(context.background_worker._thread)
        self.assertIsNone(context.task_worker._thread)

    def test_lifecycle_posts_initial_normal_avatar_plan(self):
        avatar = RecordingAvatarServer()
        context = bootstrap_app(config=AvatarEnabledConfig(), avatar_server=avatar)

        start_avatar_server(context)
        shutdown(context)

        self.assertTrue(avatar.started)
        self.assertTrue(avatar.stopped)
        self.assertEqual(len(avatar.plans), 1)
        self.assertEqual(avatar.plans[0].expression, "normal")
        self.assertTrue(avatar.plans[0].enabled)

    def test_message_dispatcher_consumes_async_task_result_without_next_user_input(self):
        output = []
        context = bootstrap_app(main_agent=TaskAgent(), message_poster=MessagePoster(sink=output.append))

        start_message_dispatcher(context)
        start_task_worker(context)
        context.message_bus.push(from_user_text("do task", user_id="01", channel_id="cli", trace_id="trace-async"))

        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline and len(output) < 2:
            time.sleep(0.05)
        shutdown(context)

        self.assertEqual(output[0], "accepted")
        self.assertEqual(output[1], "integrated: done async")
        self.assertEqual(context.message_bus.size(), 0)


if __name__ == "__main__":
    unittest.main()
