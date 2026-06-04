import unittest

from contracts.event import new_event
from contracts.task import new_task_request
from event.event_bus import EventBus
from message.message_bus import MessageBus
from message.message_factory import from_user_text
from task.task_bus import TaskBus


class BusTests(unittest.TestCase):
    def test_message_bus_fifo_and_empty(self):
        bus = MessageBus()
        first = from_user_text("one", user_id="01", channel_id="cli")
        second = from_user_text("two", user_id="01", channel_id="cli")

        self.assertTrue(bus.is_empty())
        bus.push(first)
        bus.push(second)

        self.assertEqual(bus.size(), 2)
        self.assertEqual(bus.peek(), first)
        self.assertEqual(bus.pop(), first)
        self.assertEqual(bus.pop(), second)
        self.assertIsNone(bus.pop())
        self.assertTrue(bus.is_empty())

    def test_event_bus_priority_ack_and_fail_retry(self):
        bus = EventBus()
        normal = new_event(type="normal_event", payload={}, trace_id="trace-normal", priority="normal")
        immediate = new_event(type="immediate_event", payload={}, trace_id="trace-immediate", priority="immediate")
        batch = new_event(type="batch_event", payload={}, trace_id="trace-batch", priority="batch")

        bus.push(normal)
        bus.push(batch)
        bus.push(immediate)

        self.assertEqual(bus.pop().event_id, immediate.event_id)
        normal_event = bus.pop(priority="normal")
        self.assertEqual(normal_event.event_id, normal.event_id)
        bus.fail(normal_event.event_id, {"reason": "retry"})
        self.assertEqual(bus.size(), 2)

        retried = bus.pop(priority="normal")
        self.assertEqual(retried.retry, 1)
        bus.ack(retried.event_id)
        self.assertEqual(bus.pop().event_id, batch.event_id)

    def test_event_bus_fail_exhaustion_drops_from_pending_queue(self):
        bus = EventBus()
        event = new_event(
            type="one_try",
            payload={},
            trace_id="trace-one",
            priority="normal",
            max_retry=0,
        )

        bus.push(event)
        running = bus.pop()
        bus.fail(running.event_id, {"reason": "no retry"})

        self.assertEqual(bus.size(), 0)
        self.assertIsNone(bus.pop())

    def test_task_bus_ack_and_fail(self):
        bus = TaskBus()
        task = new_task_request(
            trace_id="trace-task",
            parent_message_id="msg-1",
            user_id="01",
            channel_id="cli",
            goal="do work",
            timeout_s=30,
        )

        bus.push(task)
        self.assertEqual(bus.size(), 1)
        running = bus.pop()
        self.assertEqual(running.task_id, task.task_id)
        self.assertEqual(bus.size(), 0)
        bus.ack(running.task_id)

        failed = new_task_request(
            trace_id="trace-task-2",
            parent_message_id="msg-2",
            user_id="01",
            channel_id="cli",
            goal="fail work",
            timeout_s=30,
        )
        bus.push(failed)
        running_failed = bus.pop()
        bus.fail(running_failed.task_id, {"reason": "failed"})
        self.assertEqual(bus.size(), 0)


if __name__ == "__main__":
    unittest.main()
