import time
import unittest

from agent.mainagent.handle_final_text import normalize_final_text, split_final_text
from agent.mainagent.mainagent import MainAgent
from agent.subagent.subagent import SubAgent
from agent.subagent.task_runner import TaskRunner
from contracts.state import MessageState
from contracts.task import new_task_request
from message.message_factory import from_user_text
from prompting.chat_compose import ChatPromptComposer


def build_state(text="hello"):
    message = from_user_text(text, user_id="01", channel_id="cli", trace_id="trace-agent")
    return MessageState(
        trace_id=message.trace_id,
        user_id=message.user_id,
        channel_id=message.channel_id,
        session_id=message.session_id,
        current_message=message,
        section=[{"role": "user", "text": "old message"}],
        recent=[{"summary": "compressed context"}],
        related_memory=[{"content": "likes calm replies"}],
        diary="today was gentle",
        intent={"topic": "test"},
        favorability={"favorability": 10, "trust": 5},
        media=[],
        time_now="2026-05-30T00:00:00+08:00",
        runtime_meta={},
    )


class MockLLM:
    def __init__(self, raw):
        self.raw = raw
        self.prompts = []

    def get_response(self, prompt, response_format=None, stream=False):
        self.prompts.append((prompt, response_format, stream))
        return self.raw


class FakeToolRegistry:
    def __init__(self):
        self.calls = []

    def call_tool(self, name, args):
        self.calls.append((name, args))
        return {"success": True, "data": {"result_text": f"{name}:{args['value']}"}, "error": None}


class SlowRunner:
    def run(self, task, plan):
        time.sleep(2)
        raise AssertionError("timeout should return before this result")


class AgentPromptTests(unittest.TestCase):
    def test_chat_prompt_contains_context_and_schema(self):
        prompt = ChatPromptComposer().compose(build_state("hi"))

        self.assertIn("Shion", prompt["system"])
        self.assertEqual(prompt["messages"][1]["content"], "hi")
        context = prompt["messages"][0]["content"]
        self.assertEqual(context["compressed_recent_summary"][0]["summary"], "compressed context")
        self.assertIn("response_schema", prompt)

    def test_chat_prompt_uses_injected_persona_text(self):
        prompt = ChatPromptComposer(persona_text="Injected persona from A/E").compose(build_state("hi"))

        self.assertIn("Injected persona from A/E", prompt["system"])
        self.assertEqual(prompt["meta"]["persona_source"], "injected")

    def test_mainagent_plain_chat_does_not_create_task(self):
        agent = MainAgent(
            MockLLM(
                {
                    "final_response": "当然，我在听。",
                    "is_task": False,
                    "emotion_hint": {"mood": "gentle", "expression": "smile"},
                    "reply_intent": "chat",
                }
            )
        )

        response = agent.handle(build_state("今天聊聊天"))

        self.assertFalse(response.is_task)
        self.assertIsNone(response.task_request)
        self.assertEqual(response.final_text, "当然，我在听。")

    def test_mainagent_task_output_creates_task_request(self):
        agent = MainAgent(
            MockLLM(
                {
                    "final_response": "",
                    "is_task": True,
                    "task": {
                        "goal": "run a fake tool",
                        "tools_allowed": ["fake"],
                        "timeout_s": 30,
                        "input": {
                            "plan": {
                                "steps": [
                                    {"tool": "fake", "args": {"value": "ok"}, "ignored_step": True}
                                ],
                                "ignored_plan_field": "drop",
                            },
                            "args": {"value": "ok"},
                            "unexpected_input": "drop",
                        },
                        "unknown_task_field": "drop",
                    },
                    "emotion_hint": {"mood": "focused", "expression": "smile"},
                    "reply_intent": "task",
                    "unexpected_top_level": "drop",
                }
            )
        )

        response = agent.handle(build_state("帮我执行一个工具任务"))

        self.assertTrue(response.is_task)
        self.assertIsNotNone(response.task_request)
        self.assertEqual(response.task_request.goal, "run a fake tool")
        self.assertEqual(response.task_request.tools_allowed, ["fake"])
        self.assertTrue(response.final_text)
        self.assertNotIn("unexpected_top_level", response.raw_model_output)
        self.assertNotIn("unknown_task_field", response.raw_model_output["task"])
        self.assertEqual(
            set(response.task_request.input.keys()),
            {"user_text", "model_task", "args", "plan", "meta"},
        )
        self.assertNotIn("unexpected_input", response.task_request.input)

    def test_mainagent_unparseable_model_output_falls_back_to_text(self):
        response = MainAgent(MockLLM("plain model text")).handle(build_state("hi"))

        self.assertFalse(response.is_task)
        self.assertEqual(response.final_text, "plain model text")

    def test_mainagent_accepts_reply_alias_from_json_object_providers(self):
        response = MainAgent(MockLLM({"reply": "主链路测试通过。", "reply_intent": "chat"})).handle(build_state("hi"))

        self.assertFalse(response.is_task)
        self.assertEqual(response.final_text, "主链路测试通过。")

    def test_subagent_runs_fake_tool_and_tracks_call(self):
        registry = FakeToolRegistry()
        task = new_task_request(
            trace_id="trace-tool",
            parent_message_id="msg-parent",
            user_id="01",
            channel_id="cli",
            goal="use fake",
            input={"plan": {"steps": [{"tool": "fake", "args": {"value": "ok"}}]}},
            tools_allowed=["fake"],
            timeout_s=30,
        )

        result = SubAgent(runner=TaskRunner(registry)).handle(task)

        self.assertEqual(result.status, "success")
        self.assertEqual(result.result_text, "fake:ok")
        self.assertEqual(registry.calls, [("fake", {"value": "ok"})])
        self.assertEqual(result.data["tool_calls"][0]["tool_name"], "fake")

    def test_subagent_timeout_returns_timeout_result(self):
        task = new_task_request(
            trace_id="trace-timeout",
            parent_message_id="msg-parent",
            user_id="01",
            channel_id="cli",
            goal="slow",
            input={},
            tools_allowed=[],
            timeout_s=1,
        )

        started = time.perf_counter()
        result = SubAgent(runner=SlowRunner()).handle(task)
        elapsed = time.perf_counter() - started

        self.assertEqual(result.status, "timeout")
        self.assertLess(elapsed, 1.5)

    def test_final_text_normalize_and_split(self):
        text = '{"final_response": "你好，今天也慢慢来。"}'
        chunks = split_final_text(text, max_chunk_chars=8)

        self.assertEqual(normalize_final_text(text), "你好，今天也慢慢来。")
        self.assertGreaterEqual(len(chunks), 2)
        self.assertEqual(chunks[0].index, 0)


if __name__ == "__main__":
    unittest.main()
