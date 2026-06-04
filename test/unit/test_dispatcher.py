import unittest

from contracts.message import new_message
from contracts.response import new_agent_response
from contracts.task import new_task_request, new_task_result
from message.message_factory import from_task_result, from_user_text
from message.message_post import MessagePoster
from runtime.bootstrap import bootstrap_app
from runtime.dispatcher import MessageDispatcher


class StubAgent:
    def __init__(self, *, task_request=None, task_result_response=True):
        self.handled = []
        self.task_results = []
        self.task_request = task_request
        self.task_result_response = task_result_response

    def handle(self, state):
        self.handled.append(state)
        return new_agent_response(
            trace_id=state.trace_id,
            final_text="agent reply",
            is_task=self.task_request is not None,
            task_request=self.task_request,
        )

    def handle_task_result(self, message):
        self.task_results.append(message)
        if not self.task_result_response:
            return None
        return new_agent_response(trace_id=message.trace_id, final_text="task integrated")


class StubPlanner:
    def __init__(self):
        self.responses = []

    def plan(self, response):
        self.responses.append(response)
        return None


class BuildPlanPlanner:
    def __init__(self):
        self.calls = []

    def build_plan(self, response, chunks, channel_id):
        self.calls.append((response, chunks, channel_id))
        return {"trace_id": response.trace_id, "channel_id": channel_id, "chunks": chunks}


class DispatcherTests(unittest.TestCase):
    def build_context(self, agent):
        self.output = []
        poster = MessagePoster(sink=self.output.append)
        planner = StubPlanner()
        context = bootstrap_app(
            main_agent=agent,
            message_poster=poster,
            behaviour_planner=planner,
        )
        return context, poster, planner

    def test_agent_message_calls_handle_and_enqueues_followups(self):
        agent = StubAgent()
        context, poster, planner = self.build_context(agent)
        dispatcher = MessageDispatcher(context)
        message = from_user_text("hello", user_id="01", channel_id="cli", trace_id="trace-agent")

        dispatcher.dispatch_message(message)

        self.assertEqual(len(agent.handled), 1)
        self.assertEqual(poster.posted[0]["text"], "agent reply")
        self.assertEqual(len(planner.responses), 1)
        self.assertEqual(context.event_bus.size(), 3)
        self.assertEqual(context.task_bus.size(), 0)

    def test_dispatcher_calls_behaviour_build_plan_with_chunks_and_channel(self):
        agent = StubAgent()
        planner = BuildPlanPlanner()
        output = []
        poster = MessagePoster(sink=output.append)
        context = bootstrap_app(
            main_agent=agent,
            message_poster=poster,
            behaviour_planner=planner,
        )
        dispatcher = MessageDispatcher(context)
        message = from_user_text("hello", user_id="01", channel_id="cli", trace_id="trace-plan")

        dispatcher.dispatch_message(message)

        self.assertEqual(len(planner.calls), 1)
        response, chunks, channel_id = planner.calls[0]
        self.assertEqual(response.final_text, "agent reply")
        self.assertEqual(channel_id, "cli")
        self.assertGreaterEqual(len(chunks), 1)
        self.assertEqual(context.runtime_meta["last_presentation_plan"]["channel_id"], "cli")

    def test_agent_response_task_request_goes_to_task_bus(self):
        request = new_task_request(
            trace_id="trace-task",
            parent_message_id="msg-parent",
            user_id="01",
            channel_id="cli",
            goal="use a tool",
            timeout_s=30,
        )
        agent = StubAgent(task_request=request)
        context, poster, planner = self.build_context(agent)
        dispatcher = MessageDispatcher(context)
        message = from_user_text("please do this", user_id="01", channel_id="cli", trace_id="trace-task")

        dispatcher.dispatch_message(message)

        self.assertEqual(context.task_bus.size(), 1)
        self.assertEqual(context.task_bus.pop().task_id, request.task_id)

    def test_task_result_calls_handle_task_result(self):
        agent = StubAgent()
        context, poster, planner = self.build_context(agent)
        dispatcher = MessageDispatcher(context)
        result = new_task_result(
            task_id="task-1",
            trace_id="trace-result",
            status="success",
            result_text="done",
            data={"user_id": "01", "channel_id": "cli"},
        )
        message = from_task_result(result)

        dispatcher.dispatch_message(message)

        self.assertEqual(len(agent.task_results), 1)
        self.assertEqual(poster.posted[0]["text"], "task integrated")

    def test_user_message_goes_to_poster(self):
        agent = StubAgent()
        context, poster, planner = self.build_context(agent)
        dispatcher = MessageDispatcher(context)
        message = new_message(
            source="agent",
            target="user",
            type="text",
            content="hello user",
            user_id="01",
            channel_id="cli",
            session_id="default",
            trace_id="trace-user",
        )

        dispatcher.dispatch_message(message)

        self.assertEqual(poster.posted[0]["text"], "hello user")
        self.assertEqual(len(agent.handled), 0)

    def test_background_message_goes_to_event_bus(self):
        agent = StubAgent()
        context, poster, planner = self.build_context(agent)
        dispatcher = MessageDispatcher(context)
        message = new_message(
            source="system",
            target="background",
            type="system",
            content="background work",
            user_id="01",
            channel_id="cli",
            session_id="default",
            trace_id="trace-background",
            meta={"event_type": "session_write"},
        )

        dispatcher.dispatch_message(message)

        self.assertEqual(context.event_bus.size(), 1)
        event = context.event_bus.pop()
        self.assertEqual(event.type, "session_write")
        self.assertEqual(event.trace_id, "trace-background")


if __name__ == "__main__":
    unittest.main()
