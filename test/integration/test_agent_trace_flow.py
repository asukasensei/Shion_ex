import unittest

from agent.mainagent.mainagent import MainAgent
from contracts.task import new_task_result
from message.message_factory import from_task_result, from_user_text
from message.message_post import MessagePoster
from runtime.bootstrap import bootstrap_app
from runtime.dispatcher import MessageDispatcher


class SequenceLLM:
    def __init__(self, outputs):
        self.outputs = list(outputs)

    def get_response(self, prompt, response_format=None, stream=False):
        if not self.outputs:
            raise AssertionError("unexpected LLM call")
        return self.outputs.pop(0)


class AgentTraceFlowIntegrationTests(unittest.TestCase):
    def test_chat_task_and_task_result_keep_same_trace_id(self):
        trace_id = "trace-integrated-agent-flow"
        llm = SequenceLLM(
            [
                {
                    "final_response": "chat reply",
                    "is_task": False,
                    "emotion_hint": {"mood": "gentle", "expression": "smile"},
                    "reply_intent": "chat",
                },
                {
                    "final_response": "task accepted",
                    "is_task": True,
                    "task": {
                        "goal": "do traced work",
                        "tools_allowed": ["fake"],
                        "timeout_s": 30,
                        "input": {"args": {"value": "ok"}},
                    },
                    "emotion_hint": {"mood": "focused", "expression": "smile"},
                    "reply_intent": "task",
                },
            ]
        )
        posted = []
        context = bootstrap_app(
            main_agent=MainAgent(llm),
            message_poster=MessagePoster(sink=posted.append),
        )
        dispatcher = MessageDispatcher(context)

        chat_message = from_user_text("hello", user_id="01", channel_id="cli", trace_id=trace_id)
        dispatcher.dispatch_message(chat_message)

        self.assertEqual(context.message_poster.posted[-1]["meta"]["trace_id"], trace_id)
        self.assertEqual(_drain_event_trace_ids(context), {trace_id})

        task_message = from_user_text("please use a tool", user_id="01", channel_id="cli", trace_id=trace_id)
        dispatcher.dispatch_message(task_message)
        task_request = context.task_bus.pop()

        self.assertIsNotNone(task_request)
        self.assertEqual(task_request.trace_id, trace_id)
        self.assertEqual(context.message_poster.posted[-1]["meta"]["trace_id"], trace_id)
        self.assertEqual(_drain_event_trace_ids(context), {trace_id})

        task_result = new_task_result(
            task_id=task_request.task_id,
            trace_id=trace_id,
            status="success",
            result_text="task done",
            data={
                "user_id": "01",
                "channel_id": "cli",
                "parent_message_id": task_request.parent_message_id,
            },
        )
        dispatcher.dispatch_message(from_task_result(task_result))

        self.assertEqual(context.message_poster.posted[-1]["meta"]["trace_id"], trace_id)
        self.assertEqual(_drain_event_trace_ids(context), {trace_id})


def _drain_event_trace_ids(context):
    trace_ids = set()
    while context.event_bus.size():
        trace_ids.add(context.event_bus.pop().trace_id)
    return trace_ids


if __name__ == "__main__":
    unittest.main()
