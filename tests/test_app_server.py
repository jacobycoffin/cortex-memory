"""Contract tests for the macOS app server: real snapshot data, pulse, sandbox prune."""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import sys
import tempfile
import threading
import types
import unittest
from unittest import mock
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen

from tests._bootstrap import ROOT  # noqa: F401  (loads the checkout as `cortex`)

from cortex.store import CortexStore


def _load_server():
    path = ROOT / "app-macos" / "server.py"
    name = "cortex_app_server_under_test"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:  # pragma: no cover
        raise RuntimeError(f"could not load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


server = _load_server()


def _json_get(url: str):
    with urlopen(url, timeout=10) as response:  # noqa: S310 - loopback test server
        return response.status, json.loads(response.read().decode())


def _json_post(url: str, payload: dict, origin: str | None = None):
    body = json.dumps(payload).encode()
    request = Request(url, data=body, method="POST")
    request.add_header("Content-Type", "application/json")
    if origin:
        request.add_header("Origin", origin)
    try:
        with urlopen(request, timeout=30) as response:  # noqa: S310
            return response.status, json.loads(response.read().decode())
    except HTTPError as exc:
        return exc.code, json.loads(exc.read().decode())


class AppServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.mkdtemp(prefix="cortex-app-server-")
        cls.root = Path(cls.tmp)
        cls.db = cls.root / "snapshot.db"
        cls.store = CortexStore(cls.db)
        cls.ids = []
        for index in range(40):
            memory_id, _ = cls.store.add_memory(
                f"Fictional app contract memory {index:03d} about a workshop shelf.",
                kind="procedure" if index % 5 == 0 else "semantic",
                source_ref=f"vault:homelab/fixture-{index:03d}.md",
                source_type="vault_markdown",
                importance=0.4 + (index % 7) / 10,
                state="active" if index < 35 else "cold",
            )
            cls.ids.append(memory_id)
        for index in range(12):
            cls.store.add_edge(cls.ids[index], cls.ids[(index + 7) % len(cls.ids)], "supports")
        cls.store.close()

        os.environ.update({
            "CORTEX_APP_DIR": cls.tmp,
            "CORTEX_APP_STATIC": str(ROOT / "app"),
            "CORTEX_APP_DB": str(cls.db),
            "CORTEX_APP_SANDBOX": str(cls.root / "sandbox" / "cortex.db"),
            "CORTEX_APP_STAGING": str(cls.root / "staging.db"),
            "CORTEX_APP_STATE": str(cls.root / "collector-state.json"),
            "CORTEX_APP_SOURCES": str(cls.root / "sources"),
            "CORTEX_APP_PORT": "8799",
            "CORTEX_APP_HOST": "127.0.0.1",
            "CORTEX_APP_TOKEN": "",
            "CORTEX_LIVE_TOKEN": "",
        })
        server.configure()
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.httpd.daemon_threads = True
        server.PORT = cls.httpd.server_port
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.httpd.server_port}"

    @classmethod
    def tearDownClass(cls) -> None:
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join(timeout=5)
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_summary_and_snapshot_are_live_and_complete(self) -> None:
        status, summary = _json_get(self.base + "/api/summary")
        self.assertEqual(status, 200)
        self.assertEqual(summary["memories_total"], 40)
        self.assertEqual(summary["memories_active"], 35)
        self.assertEqual(summary["memories_cold"], 5)

        status, snapshot = _json_get(self.base + "/api/snapshot")
        self.assertEqual(status, 200)
        self.assertEqual(len(snapshot["memories"]), 40)
        self.assertEqual(snapshot["stats"]["memories"], 40)
        self.assertEqual(snapshot["stats"]["nodes"], 40)
        self.assertGreaterEqual(len(snapshot["edges"]), 10)
        self.assertEqual(snapshot["stats"]["kinds"]["procedure"], 8)
        self.assertTrue(snapshot["clusters"])
        self.assertNotIn("source_ref", snapshot["memories"][0])
        self.assertIn("cluster", snapshot["memories"][0])

    def test_pulse_carries_schema_version_and_counts(self) -> None:
        status, pulse = _json_get(self.base + "/api/pulse")
        self.assertEqual(status, 200)
        self.assertEqual(pulse["schema_version"], 1)
        self.assertEqual(len(pulse["buckets"]), 40)
        self.assertEqual(pulse["status"]["memories"]["active"], 35)
        self.assertEqual(pulse["status"]["memories"]["archived"], 0)

    def test_sources_reports_pending_before_the_collector_runs(self) -> None:
        status, sources = _json_get(self.base + "/api/sources")
        self.assertEqual(status, 200)
        names = {item["label"] for item in sources["sources"]}
        self.assertIn("IMESSAGE", names)
        self.assertTrue(all(item["stale"] for item in sources["sources"]))

    def test_live_discovery_file_is_private_and_removable(self) -> None:
        from unittest import mock

        path = Path(self.tmp) / "live.json"
        with mock.patch.object(server, "LIVE_DISCOVERY", path):
            server._write_live_discovery()
            self.assertTrue(path.is_file())
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            payload = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(payload["pid"], os.getpid())
            self.assertTrue(payload["url"].startswith("http://127.0.0.1:"))
            server._cleanup_live_discovery()
            self.assertFalse(path.exists())

    def test_memory_search_uses_fts_and_returns_ids(self) -> None:
        status, body = _json_get(self.base + "/api/memories?q=workshop&limit=5")
        self.assertEqual(status, 200)
        self.assertGreater(body["count"], 0)
        self.assertLessEqual(body["count"], 5)
        self.assertTrue(body["memories"][0]["id"])
        status, body = _json_get(self.base + "/api/memories?q=zzzznotfound&limit=5")
        self.assertEqual(status, 200)
        self.assertEqual(body["count"], 0)

    def test_token_auth_accepts_bearer_cookie_and_query(self) -> None:
        old_app, old_live = server.APP_TOKEN, server.LIVE_TOKEN
        server.APP_TOKEN = "secret-token"
        server.LIVE_TOKEN = "secret-token"
        try:
            handler = types.SimpleNamespace(headers={})
            self.assertFalse(server.Handler._authorized(handler, {}))
            handler.headers = {"Authorization": "Bearer secret-token"}
            self.assertTrue(server.Handler._authorized(handler, {}))
            handler.headers = {"Cookie": "cortex_token=" + server._token_digest("secret-token")}
            self.assertTrue(server.Handler._authorized(handler, {}))
            handler.headers = {}
            self.assertTrue(server.Handler._authorized(handler, {"token": ["secret-token"]}))
        finally:
            server.APP_TOKEN, server.LIVE_TOKEN = old_app, old_live

    def test_headless_host_and_token_configuration(self) -> None:
        old_host, old_app, old_live = server.HOST, server.APP_TOKEN, server.LIVE_TOKEN
        try:
            with mock.patch.dict(
                os.environ,
                {
                    "CORTEX_APP_HOST": "0.0.0.0",
                    "CORTEX_APP_TOKEN": "secret-token",
                    "CORTEX_LIVE_TOKEN": "",
                },
                clear=False,
            ):
                server.configure()
            self.assertEqual(server.HOST, "0.0.0.0")
            self.assertEqual(server.APP_TOKEN, "secret-token")
            self.assertEqual(server.LIVE_TOKEN, "secret-token")
        finally:
            server.HOST, server.APP_TOKEN, server.LIVE_TOKEN = old_host, old_app, old_live

    def test_token_gate_on_api_and_page_cookie(self) -> None:
        class NoRedirect(HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                return None

        old_app, old_live = server.APP_TOKEN, server.LIVE_TOKEN
        server.APP_TOKEN = "secret-token"
        server.LIVE_TOKEN = "secret-token"
        try:
            with self.assertRaises(HTTPError) as caught:
                urlopen(self.base + "/api/summary", timeout=10)
            self.assertEqual(caught.exception.code, 401)

            request = Request(self.base + "/api/summary")
            request.add_header("Authorization", "Bearer secret-token")
            with urlopen(request, timeout=10) as response:
                self.assertEqual(response.status, 200)

            opener = build_opener(NoRedirect)
            with self.assertRaises(HTTPError) as redirected:
                opener.open(self.base + "/brain?token=secret-token", timeout=10)
            self.assertEqual(redirected.exception.code, 302)
            cookie = redirected.exception.headers.get("Set-Cookie") or ""
            self.assertIn("cortex_token=", cookie)

            request = Request(self.base + "/api/summary")
            request.add_header("Cookie", cookie.split(";", 1)[0])
            with urlopen(request, timeout=10) as response:
                self.assertEqual(response.status, 200)
        finally:
            server.APP_TOKEN, server.LIVE_TOKEN = old_app, old_live

    def test_remote_same_host_origin_is_allowed(self) -> None:
        handler = types.SimpleNamespace(headers={
            "Origin": "http://brain.example:8787",
            "Host": "brain.example:8787",
        })
        self.assertTrue(server.Handler._origin_ok(handler))

    def test_brain_surface_is_served(self) -> None:
        with urlopen(self.base + "/brain", timeout=10) as response:  # noqa: S310
            body = response.read().decode()
            self.assertEqual(response.status, 200)
        self.assertIn('<canvas id="brain"', body)
        self.assertIn('src="brain.js"', body)


class DbWatcherTests(unittest.TestCase):
    def test_new_rows_become_live_events(self) -> None:
        tmp = tempfile.mkdtemp(prefix="cortex-db-watcher-")
        try:
            path = Path(tmp) / "watch.db"
            store = CortexStore(path)
            first, _ = store.add_memory("Fictional watcher seed memory.")
            bus = server.LiveBus()
            watcher = server.DbWatcher(path, bus)
            watcher._prime()
            second, _ = store.add_memory("Fictional watcher follow-up memory.")
            store.add_edge(first, second, "supports")
            store.set_state(second, "archived", reason="test")
            store.close()
            watcher.poll()
            events = bus.replay()
            names = [event["event"] for event in events]
            self.assertIn("write.commit", names)
            self.assertIn("link.create", names)
            self.assertIn("prune.apply", names)
            writes = [event for event in events if event["event"] == "write.commit"]
            self.assertTrue(any(event["memory_ids"] == [second] for event in writes))
            self.assertTrue(all("content" not in event for event in events))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class PruneServiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.mkdtemp(prefix="cortex-prune-service-")
        cls.root = Path(cls.tmp)
        cls.source = cls.root / "brain.db"
        cls.store = CortexStore(cls.source)
        for index in range(600):
            cls.store.add_memory(f"filler note {index:04d} zqx{index:04d} uniqueterm{index:04d}")
        cls.target, _ = cls.store.add_memory(
            "The Zephyrion-9 relay uses orbitalum keys for handshake."
        )
        cls.candidate, _ = cls.store.add_memory(
            "Ops notes: Zephyrion-9 relay rotates orbitalum keys every Friday; "
            "the office coffee machine is on floor three."
        )
        cls.store.add_edge(cls.target, cls.candidate, "supports", weight=0.8)
        cls.store.close()
        cls.sandbox = cls.root / "sandbox" / "cortex.db"

    @classmethod
    def tearDownClass(cls) -> None:
        import prune_service

        with prune_service._LOCK:  # noqa: SLF001 - close the test store
            if prune_service._STORE is not None:
                prune_service._STORE.close()
                prune_service._STORE = None
                prune_service._STORE_PATH = None
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self) -> None:
        import prune_service

        prune_service.configure(self.source, self.sandbox)

    def test_preview_to_apply_to_verify_leaves_the_snapshot_untouched(self) -> None:
        import sqlite3

        import prune_service

        before = sqlite3.connect(f"file:{self.source}?mode=ro", uri=True)
        before_counts = before.execute(
            "SELECT COUNT(*), SUM(state='active') FROM memories"
        ).fetchone()
        before.close()

        preview = prune_service.preview(self.target)
        self.assertTrue(preview["run_id"])
        self.assertEqual(preview["mode"], "sandbox")
        self.assertEqual(preview["target"]["action"], "archive")
        self.assertEqual(len(preview["candidates"]), 1)
        candidate = preview["candidates"][0]
        self.assertEqual(candidate["action"], "redact")
        self.assertTrue(candidate["before"])
        self.assertTrue(candidate["after"])

        result = prune_service.apply(preview["run_id"], [candidate["id"]])
        self.assertTrue(result["ok"])
        self.assertEqual(result["status"], "applied")
        self.assertTrue(result["verification"]["verified"])
        self.assertEqual(result["verification"]["failed"], 0)
        self.assertEqual(result["live_counts"]["before"], result["live_counts"]["after"])

        after = sqlite3.connect(f"file:{self.source}?mode=ro", uri=True)
        after_counts = after.execute(
            "SELECT COUNT(*), SUM(state='active') FROM memories"
        ).fetchone()
        after.close()
        self.assertEqual(before_counts, after_counts)

        sandbox = sqlite3.connect(f"file:{self.sandbox}?mode=ro", uri=True)
        target_state = sandbox.execute(
            "SELECT state FROM memories WHERE id=?", (self.target,)
        ).fetchone()[0]
        new_row = sandbox.execute(
            "SELECT supersedes_id FROM memories WHERE state='active' AND supersedes_id=?",
            (self.candidate,),
        ).fetchone()
        tombstones = sandbox.execute(
            "SELECT COUNT(*) FROM prune_edge_tombstones"
        ).fetchone()[0]
        sandbox.close()
        self.assertEqual(target_state, "archived")
        self.assertIsNotNone(new_row)
        self.assertGreaterEqual(tombstones, 1)

    def test_unverified_is_reported_as_unverified(self) -> None:
        import sqlite3

        import prune_service

        preview = prune_service.preview(self.target)
        candidate = preview["candidates"][0]["id"]
        result = prune_service.apply(preview["run_id"], [candidate])
        self.assertTrue(result["verification"]["verified"])

        sandbox = sqlite3.connect(self.sandbox)
        try:
            sandbox.execute(
                "INSERT INTO memories(id,kind,content,content_hash,source_type,"
                "source_category,created_at,updated_at,observed_at,state)"
                " VALUES('straggler','semantic',?, 'hash','test','test',"
                "'2026-11-30T00:00:00+00:00','2026-11-30T00:00:00+00:00',"
                "'2026-11-30T00:00:00+00:00','active')",
                ("A later note still says Ops notes: Zephyrion-9 relay rotates orbitalum keys every Friday;",),
            )
            sandbox.commit()
        finally:
            sandbox.close()
        checked = prune_service.verify(result["run_id"])
        self.assertFalse(checked["verification"]["verified"])
        self.assertGreaterEqual(checked["verification"]["failed"], 1)

    def test_unknown_preview_and_candidate_are_rejected(self) -> None:
        import prune_service

        with self.assertRaises(prune_service.PruneNotFound):
            prune_service.apply("not-a-run", [])
        preview = prune_service.preview(self.target)
        with self.assertRaises(ValueError):
            prune_service.apply(preview["run_id"], ["not-a-candidate"])

    def test_sandbox_replace_removes_stale_wal(self) -> None:
        import prune_service

        prune_service.ensure_sandbox()
        wal = Path(str(self.sandbox) + "-wal")
        wal.write_bytes(b"stale")
        self.sandbox.unlink()
        prune_service.configure(self.source, self.sandbox)
        prune_service.ensure_sandbox()
        self.assertFalse(wal.exists())


class HandlerContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        # Reuse the small live snapshot from AppServerTests setup shape.
        cls.tmp = tempfile.mkdtemp(prefix="cortex-app-handler-")
        cls.root = Path(cls.tmp)
        cls.db = cls.root / "snapshot.db"
        store = CortexStore(cls.db)
        for index in range(600):
            store.add_memory(f"filler {index:04d} zqx{index:04d} uniqueterm{index:04d}")
        cls.target, _ = store.add_memory(
            "The Zephyrion-9 relay uses orbitalum keys for handshake."
        )
        cls.candidate, _ = store.add_memory(
            "A synthetic candidate says Zephyrion-9 relay rotates orbitalum keys every Friday; "
            "the office coffee machine is on floor three."
        )
        store.close()
        os.environ.update({
            "CORTEX_APP_DIR": cls.tmp,
            "CORTEX_APP_STATIC": str(ROOT / "app"),
            "CORTEX_APP_DB": str(cls.db),
            "CORTEX_APP_SANDBOX": str(cls.root / "sandbox" / "cortex.db"),
            "CORTEX_APP_STAGING": str(cls.root / "staging.db"),
            "CORTEX_APP_STATE": str(cls.root / "collector-state.json"),
            "CORTEX_APP_SOURCES": str(cls.root / "sources"),
            "CORTEX_APP_PORT": "8799",
            "CORTEX_APP_HOST": "127.0.0.1",
            "CORTEX_APP_TOKEN": "",
            "CORTEX_LIVE_TOKEN": "",
        })
        server.configure()
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.httpd.daemon_threads = True
        server.PORT = cls.httpd.server_port
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.httpd.server_port}"

    @classmethod
    def tearDownClass(cls) -> None:
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join(timeout=5)
        import prune_service

        with prune_service._LOCK:  # noqa: SLF001
            if prune_service._STORE is not None:
                prune_service._STORE.close()
                prune_service._STORE = None
                prune_service._STORE_PATH = None
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_live_events_are_accepted_and_text_is_rejected(self) -> None:
        status, body = _json_post(
            self.base + "/api/events",
            {"schema_version": 1, "event": "recall.start", "trace_id": "t1", "seq": 1},
        )
        self.assertEqual(status, 202)
        self.assertTrue(body["ok"])
        status, replay = _json_get(self.base + "/api/events/replay")
        self.assertEqual(status, 200)
        self.assertTrue(any(item.get("trace_id") == "t1" for item in replay["events"]))
        status, body = _json_post(
            self.base + "/api/events",
            {"schema_version": 1, "event": "recall.start", "content": "private"},
        )
        self.assertEqual(status, 400)
        self.assertIn("must not carry", body["error"])

    def test_confirm_flag_and_origin_are_required(self) -> None:
        status, preview = _json_get(self.base + f"/api/prune/preview?id={self.target}")
        self.assertEqual(status, 200)
        candidate = preview["candidates"][0]["id"]
        status, body = _json_post(
            self.base + "/api/prune",
            {"run_id": preview["run_id"], "candidate_ids": [candidate]},
            origin=self.base,
        )
        self.assertEqual(status, 400)
        self.assertIn("confirm", body["error"])

        status, body = _json_post(
            self.base + "/api/prune",
            {"run_id": preview["run_id"], "candidate_ids": [candidate], "confirm": True},
            origin="http://evil.example",
        )
        self.assertEqual(status, 403)

        status, body = _json_post(
            self.base + "/api/prune",
            {"run_id": preview["run_id"], "candidate_ids": [candidate], "confirm": True},
            origin=self.base,
        )
        self.assertEqual(status, 200)
        self.assertTrue(body["verification"]["verified"])


if __name__ == "__main__":
    unittest.main()
