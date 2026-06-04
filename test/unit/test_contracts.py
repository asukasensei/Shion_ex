import unittest

from contracts.errors import ValidationError
from contracts.event import new_event
from contracts.message import validate_message
from contracts.task import new_task_request, task_request_from_dict
from message.message_factory import from_user_text


class ContractTests(unittest.TestCase):
    def test_invalid_message_is_rejected(self):
        message = from_user_text("hello", user_id="01", channel_id="cli")
        message.target = "bad-target"

        with self.assertRaises(ValidationError):
            validate_message(message)

    def test_invalid_event_status_and_priority_are_rejected(self):
        with self.assertRaises(ValidationError):
            new_event(type="session_write", payload={}, trace_id="trace-1", priority="urgent")

        with self.assertRaises(ValidationError):
            new_event(type="session_write", payload={}, trace_id="trace-1", status="unknown")

    def test_task_request_timeout_is_required(self):
        with self.assertRaises(ValidationError):
            new_task_request(
                trace_id="trace-1",
                parent_message_id="msg-1",
                user_id="01",
                channel_id="cli",
                goal="do something",
                timeout_s=0,
            )

        with self.assertRaises(ValidationError):
            task_request_from_dict(
                {
                    "task_id": "task-1",
                    "trace_id": "trace-1",
                    "parent_message_id": "msg-1",
                    "user_id": "01",
                    "channel_id": "cli",
                    "goal": "do something",
                    "input": {},
                    "tools_allowed": [],
                    "return_policy": "message_bus",
                    "created_at": "2026-05-30T00:00:00+00:00",
                }
            )

    def test_trace_id_is_preserved_across_contracts(self):
        trace_id = "trace-shared"
        message = from_user_text("hello", user_id="01", channel_id="cli", trace_id=trace_id)
        event = new_event(type="session_write", payload={}, trace_id=trace_id)
        task = new_task_request(
            trace_id=trace_id,
            parent_message_id=message.message_id,
            user_id=message.user_id,
            channel_id=message.channel_id,
            goal="do something",
            timeout_s=30,
        )

        self.assertEqual(message.trace_id, trace_id)
        self.assertEqual(event.trace_id, trace_id)
        self.assertEqual(task.trace_id, trace_id)


if __name__ == "__main__":
    unittest.main()
