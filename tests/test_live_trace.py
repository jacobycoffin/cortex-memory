from __future__ import annotations

import json
import os
import tempfile
import threading
import time
import unittest
import uuid
from pathlib import Path
from unittest import mock

from tests._bootstrap import ROOT  # noqa: F401  (loads the package as ``cortex``)

from cortex import live_trace
from cortex.client import CortexMemory
from cortex.mcp_server import _call_tool
from cortex.store import CortexStore


def _synthetic(prefix: str) -> str:
    """Generate opaque fixture text so no real memory or query is in this file."""

    return f"{prefix}-{uuid.uuid4().hex}"


class LiveDiscoveryTests(unittest.TestCase):
    def setUp(self) -> None:
        live_trace._discovery_cache = (0.0, None, None)

    def _write(self, path: Path, payload: dict) -> None:
        path.write_text(json.dumps(payload), encoding="utf-8")
        os.chmod(path, 0o600)

    def _clear(self, path: Path) -> None:
        live_trace._discovery_cache = (0.0, None, None)
        self.addCleanup(lambda: live_trace._discovery_cache.__setattr__((0.0, None, None)))

    def test_local_discovery_file_is_used_when_env_is_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "live.json"
            self._write(path, {"url": "http://127.0.0.1:8787/api/events", "token": "tok", "pid": os.getpid()})
            with mock.patch.dict(
                os.environ,
                {live_trace.LIVE_URL_ENV: "", live_trace.LIVE_TOKEN_ENV: "", live_trace.LIVE_DISCOVERY_ENV: str(path)},
                clear=False,
            ):
                live_trace._discovery_cache = (0.0, None, None)
                self.assertEqual(live_trace._live_url(), "http://127.0.0.1:8787/api/events")
                self.assertEqual(live_trace._live_token(), "tok")

    def test_dead_pid_and_remote_urls_are_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "live.json"
            self._write(path, {"url": "http://127.0.0.1:8787/api/events", "pid": 2_000_000})
            with mock.patch.dict(
                os.environ,
                {live_trace.LIVE_URL_ENV: "", live_trace.LIVE_DISCOVERY_ENV: str(path)},
                clear=False,
            ):
                live_trace._discovery_cache = (0.0, None, None)
                self.assertIsNone(live_trace._live_url())
            self._write(path, {"url": "https://example.com/api/events", "pid": os.getpid()})
            with mock.patch.dict(
                os.environ,
                {live_trace.LIVE_URL_ENV: "", live_trace.LIVE_DISCOVERY_ENV: str(path)},
                clear=False,
            ):
                live_trace._discovery_cache = (0.0, None, None)
                self.assertIsNone(live_trace._live_url())

    def test_environment_wins_over_discovery(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "live.json"
            self._write(path, {"url": "http://127.0.0.1:8787/api/events", "pid": os.getpid()})
            with mock.patch.dict(
                os.environ,
                {
                    live_trace.LIVE_URL_ENV: "http://127.0.0.1:9999/api/events",
                    live_trace.LIVE_DISCOVERY_ENV: str(path),
                },
                clear=False,
            ):
                live_trace._discovery_cache = (0.0, None, None)
                self.assertEqual(live_trace._live_url(), "http://127.0.0.1:9999/api/events")


class _Collector:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []

    def __call__(self, event: str, **fields: object) -> dict:
        self.calls.append((event, dict(fields)))
        return {"event": event}

    @property
    def names(self) -> list[str]:
        return [event for event, _ in self.calls]


class LiveTraceEnvelopeTests(unittest.TestCase):
    def setUp(self) -> None:
        live_trace._discovery_cache = (0.0, None, None)

    def test_no_url_is_a_noop_and_never_calls_network(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing = str(Path(tmp) / "missing.json")
            with mock.patch.dict(
                os.environ,
                {live_trace.LIVE_URL_ENV: "", live_trace.LIVE_DISCOVERY_ENV: missing},
                clear=False,
            ):
                live_trace._discovery_cache = (0.0, None, None)
                with mock.patch.object(live_trace.urllib.request, "urlopen") as urlopen:
                    self.assertIsNone(live_trace.emit("recall.start"))
                    live_trace.flush(0.05)
                    urlopen.assert_not_called()

    def test_invalid_url_is_a_noop(self) -> None:
        with mock.patch.dict(os.environ, {live_trace.LIVE_URL_ENV: "file:///not-a-live-url"}, clear=False):
            with mock.patch.object(live_trace.urllib.request, "urlopen") as urlopen:
                self.assertIsNone(live_trace.emit("recall.start"))
                live_trace.flush(0.05)
                urlopen.assert_not_called()

    def test_envelope_is_content_free(self) -> None:
        query_text = _synthetic("query")
        memory_id = _synthetic("memory")
        captured: list[dict] = []
        with mock.patch.dict(
            os.environ,
            {live_trace.LIVE_URL_ENV: "http://127.0.0.1:9/api/events"},
            clear=False,
        ):
            with mock.patch.object(
                live_trace,
                "_dispatch",
                side_effect=lambda payload, url, token: captured.append(payload),
            ):
                payload = live_trace.emit(
                    "recall.end",
                    memory_ids=[memory_id],
                    edge={"src": memory_id, "dst": "memory-two", "relation": "related"},
                    score=[0.75],
                    latency_ms=1.25,
                    query_hash=live_trace.hash_query(query_text),
                    session_id="session-one",
                    content=query_text,
                    query=query_text,
                    reason=query_text,
                    message=query_text,
                )

        self.assertIsNotNone(payload)
        self.assertEqual(captured, [payload])
        expected = {
            "schema_version",
            "trace_id",
            "span_id",
            "seq",
            "ts",
            "event",
            "memory_ids",
            "edge",
            "score",
            "latency_ms",
            "query_hash",
            "session_id",
        }
        self.assertEqual(set(payload), expected)
        self.assertEqual(payload["schema_version"], 1)
        self.assertEqual(payload["memory_ids"], [memory_id])
        self.assertEqual(payload["score"], [0.75])
        self.assertEqual(payload["query_hash"], live_trace.hash_query(query_text))
        serialized = json.dumps(payload)
        self.assertNotIn(query_text, serialized)
        for forbidden in ("content", "query", "reason", "message"):
            self.assertNotIn(forbidden, payload)

    def test_query_hash_is_stable_and_truncated(self) -> None:
        query_text = _synthetic("query")
        first = live_trace.hash_query(query_text)
        self.assertEqual(first, live_trace.hash_query(query_text))
        self.assertEqual(len(first), 16)
        self.assertRegex(first, r"^[0-9a-f]{16}$")
        self.assertNotEqual(first, live_trace.hash_query(query_text + "x"))

    def test_emit_returns_before_slow_delivery(self) -> None:
        release = threading.Event()

        def slow_delivery(payload: dict, url: str, token: str | None) -> None:
            release.wait(0.5)

        with mock.patch.dict(
            os.environ,
            {live_trace.LIVE_URL_ENV: "http://127.0.0.1:9/api/events"},
            clear=False,
        ):
            with mock.patch.object(live_trace, "_post", side_effect=slow_delivery):
                started = time.perf_counter()
                payload = live_trace.emit("recall.start")
                elapsed = time.perf_counter() - started
        release.set()
        live_trace.flush(1.0)
        self.assertIsNotNone(payload)
        self.assertLess(elapsed, 0.2)

    def test_dispatch_failure_does_not_escape_emit(self) -> None:
        with mock.patch.dict(
            os.environ,
            {live_trace.LIVE_URL_ENV: "http://127.0.0.1:9/api/events"},
            clear=False,
        ):
            with mock.patch.object(live_trace, "_dispatch", side_effect=RuntimeError("no thread")):
                payload = live_trace.emit("recall.start")
        self.assertIsNotNone(payload)

    def test_post_swallows_network_errors(self) -> None:
        with mock.patch.object(
            live_trace.urllib.request,
            "urlopen",
            side_effect=OSError("visualizer down"),
        ):
            live_trace._post({"event": "recall.start"}, "http://127.0.0.1:9/api/events", None)

    def test_trace_context_nests_and_resets(self) -> None:
        with live_trace.trace_context(trace_id="trace-one", session_id="session-one") as outer:
            self.assertEqual(outer.next_seq(), 1)
            with live_trace.trace_context() as inner:
                self.assertEqual(inner.trace_id, "trace-one")
                self.assertEqual(inner.session_id, "session-one")
                self.assertNotEqual(inner.span_id, outer.span_id)
                self.assertEqual(inner.next_seq(), 2)
            self.assertIs(live_trace.current_trace(), outer)
        self.assertIsNone(live_trace.current_trace())


class InstrumentationTests(unittest.TestCase):
    def test_mcp_tool_events_carry_ids_and_scores_only(self) -> None:
        query_text = _synthetic("query")
        content_text = _synthetic("content")
        collector = _Collector()

        class FakeService:
            def search(self, query: str, **kwargs: object) -> list[dict]:
                return [{"id": "memory-one", "score": 0.75, "content": query}]

            def remember(self, content: str, **kwargs: object) -> dict:
                return {"id": "memory-two", "created": True, "content": content}

            def forget(self, memory_id: str, reason: str = "forget") -> dict:
                return {"id": memory_id, "archived": True, "reason": reason}

        with mock.patch.object(live_trace, "emit", side_effect=collector):
            search = _call_tool(FakeService(), "memory_search", {"query": query_text, "limit": 2})
            written = _call_tool(FakeService(), "remember", {"content": content_text, "session_id": "s"})
            forgotten = _call_tool(FakeService(), "forget", {"id": "memory-two", "reason": content_text})
        self.assertEqual(len(search["trace_id"]), 32)
        self.assertEqual(len(written["trace_id"]), 32)
        self.assertEqual(len(forgotten["trace_id"]), 32)

        self.assertEqual(
            collector.names,
            ["recall.start", "recall.end", "write.propose", "write.commit", "archive"],
        )
        recall_end = collector.calls[1][1]
        self.assertEqual(recall_end["memory_ids"], ["memory-one"])
        self.assertEqual(recall_end["score"], [0.75])
        self.assertIn("query_hash", recall_end)
        self.assertEqual(collector.calls[3][1]["memory_ids"], ["memory-two"])
        self.assertEqual(collector.calls[4][1]["memory_ids"], ["memory-two"])
        serialized = json.dumps([fields for _, fields in collector.calls])
        self.assertNotIn(query_text, serialized)
        self.assertNotIn(content_text, serialized)

    def test_client_recall_emits_three_content_free_events(self) -> None:
        memory_text = _synthetic("memory")
        query_text = _synthetic("query")
        collector = _Collector()
        with tempfile.TemporaryDirectory() as tmp:
            with CortexMemory(Path(tmp) / "cortex.db") as memory:
                memory.remember(memory_text, source_category="USER_EXPLICIT")
                with mock.patch.object(live_trace, "emit", side_effect=collector):
                    batch = memory.recall(query_text, session_id="session-one")

        self.assertEqual(
            collector.names,
            ["recall.start", "recall.candidates", "recall.end"],
        )
        self.assertEqual(collector.calls[0][1]["query_hash"], live_trace.hash_query(query_text))
        self.assertEqual(collector.calls[2][1]["query_hash"], live_trace.hash_query(query_text))
        self.assertEqual(collector.calls[2][1]["session_id"], "session-one")
        self.assertIsNotNone(batch)
        serialized = json.dumps([fields for _, fields in collector.calls])
        self.assertNotIn(memory_text, serialized)
        self.assertNotIn(query_text, serialized)

    def test_store_edge_and_state_events_carry_no_reason_or_content(self) -> None:
        content_one = _synthetic("memory")
        content_two = _synthetic("memory")
        secret_reason = _synthetic("reason")
        collector = _Collector()
        with tempfile.TemporaryDirectory() as tmp:
            store = CortexStore(Path(tmp) / "cortex.db")
            try:
                first_id, _ = store.add_memory(content_one)
                second_id, _ = store.add_memory(content_two)
                with mock.patch.object(live_trace, "emit", side_effect=collector):
                    self.assertTrue(
                        store.add_edge(
                            first_id,
                            second_id,
                            "related",
                            explanation=secret_reason,
                        )
                    )
                    self.assertTrue(store.set_state(second_id, "archived", reason=secret_reason))
                    self.assertTrue(store.set_state(first_id, "cold", reason=secret_reason))
            finally:
                store.close()

        self.assertEqual(collector.names, ["link.create", "prune.apply", "prune.apply"])
        link = collector.calls[0][1]
        expected_ids = sorted((first_id, second_id))
        self.assertEqual(link["memory_ids"], expected_ids)
        self.assertEqual(link["edge"]["src"], expected_ids[0])
        self.assertEqual(link["edge"]["dst"], expected_ids[1])
        self.assertEqual(link["edge"]["src_id"], expected_ids[0])
        self.assertEqual(link["edge"]["dst_id"], expected_ids[1])
        self.assertEqual(link["edge"]["relation"], "related")
        archive = collector.calls[1][1]
        self.assertEqual(archive["memory_ids"], [second_id])
        self.assertEqual(archive["from_state"], "active")
        self.assertEqual(archive["to_state"], "archived")
        prune = collector.calls[2][1]
        self.assertEqual(prune["memory_ids"], [first_id])
        self.assertEqual(prune["from_state"], "active")
        self.assertEqual(prune["to_state"], "cold")
        serialized = json.dumps([fields for _, fields in collector.calls])
        self.assertNotIn(content_one, serialized)
        self.assertNotIn(content_two, serialized)
        self.assertNotIn(secret_reason, serialized)


if __name__ == "__main__":
    unittest.main()
