import time
import unittest

from message.message_factory import from_user_text
from state.state_builder import StateBuilder


class SlowMemoryApi:
    def search(self, query, user_id, top_k=5):
        time.sleep(0.2)
        return [{"memory_id": "slow", "content": query, "user_id": user_id}]


class CountingRecentApi:
    def __init__(self):
        self.session_reads = 0
        self.recent_reads = 0

    def read_session(self):
        self.session_reads += 1
        return [{"role": "user", "text": "cached session"}]

    def read_recent(self):
        self.recent_reads += 1
        return [{"summary": "cached recent"}]


class VerboseRecentApi:
    def read_session(self):
        return [
            {
                "id": "session-1",
                "trace_id": "trace-1",
                "dedupe_key": "session:event-1",
                "source_ids": ["old-1", "old-2"],
                "created_at": "2026-06-03T00:00:00+00:00",
                "user": "hello",
                "agent": "hi",
                "meta": {"channel_id": "cli"},
            }
        ]

    def read_recent(self):
        return [
            {
                "id": "recent-1",
                "trace_id": "trace-2",
                "source_ids": ["session-1"],
                "created_at": "2026-06-03T00:01:00+00:00",
                "summary": "User: hello\nShion: hi",
                "items": [{"created_at": "2026-06-03T00:00:00+00:00", "user": "hello", "agent": "hi"}],
                "meta": {"compression": "fallback_recent"},
            }
        ]


class StateBuilderLatencyTests(unittest.TestCase):
    def test_memory_search_timeout_keeps_state_build_fast(self):
        builder = StateBuilder(memory_api=SlowMemoryApi(), memory_timeout_s=0.01, cache_ttl_s=0)
        message = from_user_text("hello", user_id="01", channel_id="cli", trace_id="trace-slow-memory")

        started_at = time.perf_counter()
        state = builder.build(message)
        elapsed_ms = (time.perf_counter() - started_at) * 1000

        self.assertLess(elapsed_ms, 120)
        self.assertEqual(state.related_memory, [])
        self.assertTrue(state.runtime_meta["state_builder"]["memory"]["timed_out"])

    def test_recent_reads_are_cached_for_short_bursts(self):
        recent = CountingRecentApi()
        builder = StateBuilder(recent_api=recent, cache_ttl_s=5)
        message = from_user_text("hello", user_id="01", channel_id="cli", trace_id="trace-cache")

        first = builder.build(message)
        second = builder.build(message)

        self.assertEqual(first.section, second.section)
        self.assertEqual(first.recent, second.recent)
        self.assertEqual(recent.session_reads, 1)
        self.assertEqual(recent.recent_reads, 1)
        self.assertTrue(second.runtime_meta["state_builder"]["session"]["cached"])
        self.assertTrue(second.runtime_meta["state_builder"]["recent"]["cached"])

    def test_recent_context_filters_storage_metadata(self):
        builder = StateBuilder(recent_api=VerboseRecentApi(), cache_ttl_s=0)
        message = from_user_text("hello", user_id="01", channel_id="cli", trace_id="trace-compact")

        state = builder.build(message)

        self.assertEqual(state.section, [{"time": "2026-06-03T00:00:00+00:00", "user": "hello", "agent": "hi"}])
        self.assertEqual(
            state.recent,
            [
                {
                    "time": "2026-06-03T00:01:00+00:00",
                    "summary": "User: hello\nShion: hi",
                    "items": [{"time": "2026-06-03T00:00:00+00:00", "user": "hello", "agent": "hi"}],
                }
            ],
        )
        self.assertNotIn("source_ids", str(state.section))
        self.assertNotIn("meta", str(state.recent))


if __name__ == "__main__":
    unittest.main()
