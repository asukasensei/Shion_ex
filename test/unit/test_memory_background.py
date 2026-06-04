import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from background_worker.background_worker import BackgroundWorker
from contracts.event import new_event
from memory.api_layer import MemoryApi
from memory.recent_storage.recent_store import RecentStorageApi
from message.message_bus import MessageBus
from storage_client.file_store import FileStore
from event.event_bus import EventBus


class ConfigStub:
    def get_storage(self):
        return {"recent_max_count": 2, "recent_max_chars": 10000}


class MemoryBackgroundTests(unittest.TestCase):
    def build_worker(self, root, *, heartbeat_context=None, memory_api=None):
        store = FileStore()
        event_bus = EventBus()
        message_bus = MessageBus()
        recent = RecentStorageApi(store=store, root=Path(root) / "recent")
        memory = memory_api or MemoryApi(store=store, path=Path(root) / "memory" / "memories.json")
        worker = BackgroundWorker(
            event_bus=event_bus,
            message_bus=message_bus,
            recent_storage=recent,
            memory_api=memory,
            store=store,
            config=ConfigStub(),
            heartbeat_context=heartbeat_context or {},
        )
        return worker, event_bus, message_bus, recent, memory

    def test_file_store_json_text_and_jsonl(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = FileStore()
            json_path = Path(tmp) / "data.json"
            text_path = Path(tmp) / "note.md"
            log_path = Path(tmp) / "events.jsonl"

            store.atomic_write_json(str(json_path), {"ok": True})
            store.atomic_write_text(str(text_path), "hello")
            store.append_jsonl(str(log_path), {"id": "1", "trace_id": "trace-1"})

            self.assertEqual(store.read_json(str(json_path)), {"ok": True})
            self.assertEqual(store.read_text(str(text_path)), "hello")
            lines = log_path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(json.loads(lines[0])["trace_id"], "trace-1")

    def test_file_store_falls_back_when_atomic_replace_is_unavailable(self):
        with tempfile.TemporaryDirectory() as tmp:
            FileStore._replace_support_by_dir.clear()
            store = FileStore()
            json_path = Path(tmp) / "fallback.json"

            with patch("storage_client.file_store.os.replace", side_effect=PermissionError("replace denied")):
                store.atomic_write_json(str(json_path), {"ok": True})
                store.atomic_write_json(str(json_path), {"ok": "again"})

            self.assertEqual(store.read_json(str(json_path)), {"ok": "again"})

    def test_session_write_can_trigger_recent_compress(self):
        with tempfile.TemporaryDirectory() as tmp:
            worker, event_bus, _, recent, _ = self.build_worker(tmp)

            for index in range(2):
                event_bus.push(
                    new_event(
                        type="session_write",
                        trace_id=f"trace-{index}",
                        payload={
                            "user_id": "01",
                            "channel_id": "cli",
                            "session_id": "default",
                            "dialogue": {"user": f"user {index}", "agent": f"agent {index}"},
                        },
                    )
                )

            self.assertTrue(worker.consume_event_once())
            self.assertEqual(len(recent.read_session()), 1)
            self.assertTrue(worker.consume_event_once())
            self.assertEqual(event_bus.size(), 1)
            self.assertTrue(worker.consume_event_once())

            self.assertEqual(len(recent.read_recent()), 1)
            self.assertEqual(len(recent.read_daily()), 1)
            self.assertEqual(recent.read_session(), [])
            compressed = recent.read_recent()[0]
            self.assertNotIn("source_ids", compressed)
            self.assertEqual(compressed["items"][0]["user"], "user 0")
            self.assertEqual(compressed["items"][0]["agent"], "agent 0")

    def test_same_trace_session_events_are_not_deduped(self):
        with tempfile.TemporaryDirectory() as tmp:
            worker, event_bus, _, recent, _ = self.build_worker(tmp)

            for index in range(2):
                event_bus.push(
                    new_event(
                        type="session_write",
                        trace_id="trace-shared",
                        payload={
                            "user_id": "01",
                            "dialogue": {"user": f"turn {index}", "agent": f"reply {index}"},
                        },
                    )
                )

            self.assertTrue(worker.consume_event_once())
            self.assertTrue(worker.consume_event_once())

            self.assertEqual(len(recent.read_session()), 2)
            self.assertEqual({item["user"] for item in recent.read_session()}, {"turn 0", "turn 1"})

    def test_memory_extract_writes_searchable_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            worker, event_bus, _, _, memory = self.build_worker(tmp)
            event_bus.push(
                new_event(
                    type="memory_extract",
                    trace_id="trace-memory",
                    payload={
                        "user_id": "01",
                        "dialogue": {"user": "I like ramen and late-night jazz.", "agent": "I will remember that."},
                    },
                )
            )

            self.assertTrue(worker.consume_event_once())
            results = memory.search("ramen", user_id="01")

            self.assertEqual(len(results), 1)
            self.assertIn("ramen", results[0].content.lower())
            self.assertTrue(results[0].meta["fallback"])
            self.assertEqual(results[0].meta["generator"], "fallback_heuristic_memory")

    def test_task_log_write_uses_file_store_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            worker, event_bus, _, _, _ = self.build_worker(tmp)
            worker.handler.task_log_writer.path = str(Path(tmp) / "task" / "task.json")
            event_bus.push(
                new_event(
                    type="task_log_write",
                    trace_id="trace-task",
                    payload={
                        "task_id": "task-1",
                        "status": "success",
                        "tool_calls": [{"name": "rw", "status": "ok"}],
                    },
                )
            )

            self.assertTrue(worker.consume_event_once())

            log_path = Path(tmp) / "task" / "task.json"
            data = json.loads(log_path.read_text(encoding="utf-8"))
            self.assertEqual(data[0]["trace_id"], "trace-task")
            self.assertEqual(data[0]["task_id"], "task-1")
            self.assertEqual(data[0]["status"], "success")
            self.assertEqual(data[0]["tool_calls"][0]["name"], "rw")

    def test_heartbeat_uses_message_bus(self):
        with tempfile.TemporaryDirectory() as tmp:
            worker, _, message_bus, _, _ = self.build_worker(
                tmp,
                heartbeat_context={"force": True, "user_id": "01", "channel_id": "cli"},
            )

            worker.run_scheduled_jobs()
            message = message_bus.pop()

            self.assertIsNotNone(message)
            self.assertEqual(message.source, "heartbeat")
            self.assertEqual(message.target, "agent")
            self.assertIn("heartbeat_reason", message.meta)

    def test_worker_catches_storage_failures(self):
        class FailingMemoryApi:
            def write(self, record):
                raise RuntimeError("database unavailable")

            def list_records(self, user_id=None):
                return []

        with tempfile.TemporaryDirectory() as tmp:
            worker, event_bus, _, _, _ = self.build_worker(tmp, memory_api=FailingMemoryApi())
            event_bus.push(
                new_event(
                    type="memory_extract",
                    trace_id="trace-fail",
                    payload={
                        "user_id": "01",
                        "dialogue": {"user": "Please remember I like tea.", "agent": "Okay."},
                    },
                    max_retry=0,
                )
            )

            self.assertTrue(worker.consume_event_once())
            self.assertIsInstance(worker.last_error, RuntimeError)
            self.assertEqual(event_bus.size(), 0)


if __name__ == "__main__":
    unittest.main()
