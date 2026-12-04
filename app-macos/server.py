#!/usr/bin/env python3
"""Cortex app for macOS: serves the UI over a local snapshot and reports collector state.

Three jobs, one process:
  * the window you look at  — static app + read-only JSON API over cortex.db
  * the local collector     — watches the Mac's databases, stages proposals, and
                              reports per-source freshness so the app can say
                              "imessage fresh, mail stale" instead of pretending
  * the prune sandbox       — previews and applies cascade prunes to a copy of
                              the snapshot; the read-only brain is never written

Everything binds 127.0.0.1. The brain snapshot is opened read-only. Applying a
prune is a deliberate, click-only action against ``sandbox/cortex.db``.
"""
from __future__ import annotations

import atexit
import fcntl
import hashlib
import hmac
import json
import os
import queue
import re
import sqlite3
import sys
import threading
from collections import deque
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

_APP_DIR = Path(__file__).resolve().parent
if str(_APP_DIR) not in sys.path:
    sys.path.insert(0, str(_APP_DIR))

import collector as collector_module  # noqa: E402
import prune_service as prune_module  # noqa: E402

HOME = Path.home()
MIME = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
}

# Cluster keys are deliberately a whitelist. The database carries vault
# folder names, entity names, and hostnames; none of those belong on screen.
SAFE_CLUSTERS = frozenset(
    """
    homelab research plans references daily projects finance environment services
    tools people work faith lifelog manual engineering music logistics benchmarks
    vault agent conversations builtin procedure preference episode operational
    decision prospective identity other
    """.split()
)
CLUSTER_LABELS = {
    "homelab": "HOMELAB",
    "research": "RESEARCH",
    "plans": "PLANS",
    "references": "REFERENCES",
    "daily": "DAILY",
    "projects": "PROJECTS",
    "finance": "FINANCE",
    "environment": "ENVIRONMENT",
    "services": "SERVICES",
    "tools": "TOOLS",
    "people": "PEOPLE",
    "work": "WORK",
    "faith": "FAITH",
    "lifelog": "LIFELOG",
    "manual": "MANUAL",
    "engineering": "ENGINEERING",
    "music": "MUSIC",
    "logistics": "LOGISTICS",
    "benchmarks": "BENCHMARKS",
    "vault": "VAULT",
    "agent": "AGENT",
    "conversations": "CONVERSATIONS",
    "builtin": "BUILTIN",
    "procedure": "PROCEDURE",
    "preference": "PREFERENCE",
    "episode": "EPISODE",
    "operational": "OPERATIONAL",
    "decision": "DECISION",
    "prospective": "PROSPECTIVE",
    "identity": "IDENTITY",
    "other": "OTHER",
}
CLUSTER_ORDER = [
    "homelab", "research", "plans", "references", "daily", "projects",
    "finance", "environment", "tools", "people", "work", "faith",
    "lifelog", "services", "manual", "engineering", "music", "logistics",
    "benchmarks", "vault", "agent", "conversations", "builtin",
    "procedure", "preference", "episode", "operational", "decision",
    "prospective", "identity", "other",
]

APP_DIR = HOME / "Cortex"
STATIC = APP_DIR / "app"
DB_PATH = APP_DIR / "cortex.db"
SANDBOX_PATH = APP_DIR / "sandbox" / "cortex.db"
STAGING_PATH = APP_DIR / "staging.db"
STATE_PATH = APP_DIR / "collector-state.json"
SOURCE_ROOT = APP_DIR / "sources"
HOST = "127.0.0.1"
PORT = 8787
LIVE_TOKEN = ""
APP_TOKEN = ""
LOCK_PATH = HOME / "Cortex" / "server.lock"
LIVE_DISCOVERY = HOME / ".cortex" / "live.json"
_LOCK_HANDLE = None


class LiveBus:
    """Small in-memory event bus for the brain view. No memory text."""

    def __init__(self, maxlen: int = 2000) -> None:
        self._lock = threading.Lock()
        self._events = deque(maxlen=maxlen)
        self._subscribers: set[queue.Queue] = set()

    def publish(self, event: dict) -> None:
        with self._lock:
            self._events.append(event)
            subscribers = list(self._subscribers)
        for subscriber in subscribers:
            try:
                subscriber.put_nowait(event)
            except queue.Full:
                pass

    def subscribe(self) -> queue.Queue:
        subscriber: queue.Queue = queue.Queue(maxsize=256)
        with self._lock:
            self._subscribers.add(subscriber)
        return subscriber

    def unsubscribe(self, subscriber: queue.Queue) -> None:
        with self._lock:
            self._subscribers.discard(subscriber)

    def replay(self, since: int | None = None, limit: int = 200) -> list[dict]:
        with self._lock:
            events = list(self._events)
        if since is not None:
            events = [event for event in events if int(event.get("seq") or 0) > since]
        return events[-limit:]

    def count(self) -> int:
        with self._lock:
            return len(self._events)


LIVE = LiveBus()


def configure() -> None:
    """Re-read environment config. Tests call this after changing env."""
    global APP_DIR, STATIC, DB_PATH, SANDBOX_PATH, STAGING_PATH, STATE_PATH, SOURCE_ROOT, PORT
    APP_DIR = Path(os.environ.get("CORTEX_APP_DIR", HOME / "Cortex")).expanduser()
    STATIC = Path(os.environ.get("CORTEX_APP_STATIC", APP_DIR / "app")).expanduser()
    DB_PATH = Path(os.environ.get("CORTEX_APP_DB", APP_DIR / "cortex.db")).expanduser()
    SANDBOX_PATH = Path(
        os.environ.get("CORTEX_APP_SANDBOX", APP_DIR / "sandbox" / "cortex.db")
    ).expanduser()
    STAGING_PATH = Path(
        os.environ.get("CORTEX_APP_STAGING", APP_DIR / "staging.db")
    ).expanduser()
    STATE_PATH = Path(
        os.environ.get("CORTEX_APP_STATE", APP_DIR / "collector-state.json")
    ).expanduser()
    SOURCE_ROOT = Path(
        os.environ.get("CORTEX_APP_SOURCES", APP_DIR / "sources")
    ).expanduser()
    global LOCK_PATH
    LOCK_PATH = APP_DIR / "server.lock"
    PORT = int(os.environ.get("CORTEX_APP_PORT", "8787"))
    global HOST, LIVE_TOKEN, APP_TOKEN
    HOST = os.environ.get("CORTEX_APP_HOST", "127.0.0.1").strip() or "127.0.0.1"
    APP_TOKEN = os.environ.get("CORTEX_APP_TOKEN", "").strip()
    LIVE_TOKEN = os.environ.get("CORTEX_LIVE_TOKEN", "").strip() or APP_TOKEN
    prune_module.configure(DB_PATH, SANDBOX_PATH)
    collector_module.configure(
        state_path=STATE_PATH,
        staging_db=STAGING_PATH,
        source_root=SOURCE_ROOT,
        port=PORT,
    )


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def db() -> sqlite3.Connection:
    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, timeout=5)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA query_only=ON")
    con.execute("PRAGMA busy_timeout=5000")
    return con


def _counts(path: Path) -> dict:
    if not path.is_file():
        return {"total": 0, "active": 0, "cold": 0, "archived": 0, "edges": 0}
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
    try:
        row = con.execute(
            "SELECT COUNT(*) total,"
            " SUM(state='active') active,"
            " SUM(state='cold') cold,"
            " SUM(state='archived') archived"
            " FROM memories"
        ).fetchone()
        edges = con.execute("SELECT COUNT(*) FROM edges").fetchone()[0]
        return {
            "total": int(row[0] or 0),
            "active": int(row[1] or 0),
            "cold": int(row[2] or 0),
            "archived": int(row[3] or 0),
            "edges": int(edges or 0),
        }
    finally:
        con.close()


def cluster_key(source_ref: str | None, source_type: str | None, kind: str | None) -> str:
    """A safe, generic cluster key. Never echo a vault folder or entity name."""
    ref = str(source_ref or "")
    if ref.startswith("vault:"):
        tail = ref[len("vault:"):]
        segment = tail.split("/", 1)[0].strip().casefold()
        if segment and segment != ":":
            cleaned = "".join(ch for ch in segment if ch.isalnum() or ch in "_-")[:24]
            if cleaned in SAFE_CLUSTERS:
                return cleaned
            return "other"
        return "vault"
    stype = str(source_type or "").casefold()
    if stype in {"user_turn", "assistant_turn"}:
        return "conversations"
    if stype == "agent_tool_proposal":
        return "agent"
    if stype == "builtin_memory":
        return "builtin"
    if stype == "imessage":
        return "conversations"
    k = str(kind or "").casefold()
    if k in {"procedure", "preference", "episode", "operational", "decision",
             "prospective", "identity"}:
        return k
    return "other"


def _memory_select(limit: int = 0) -> tuple[str, tuple]:
    sql = (
        "SELECT id, kind, substr(content,1,400) AS content, state, importance,"
        " strength, confidence, used_count, validated_count, confirmed_count,"
        " last_used_at, pinned, source_ref, source_type, created_at"
        " FROM memories WHERE state IN ('active','cold')"
        " ORDER BY (COALESCE(importance,0) * COALESCE(strength,0.5)) DESC, id"
    )
    if limit and limit > 0:
        return sql + " LIMIT ?", (limit,)
    return sql, ()


def _p95(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, int(round(0.95 * (len(ordered) - 1))))
    return float(ordered[index])


def api_summary() -> dict:
    con = db()
    try:
        row = con.execute(
            "SELECT COUNT(*) total,"
            " SUM(state='active') active,"
            " SUM(state='cold') cold,"
            " SUM(state='archived') archived"
            " FROM memories"
        ).fetchone()
        edges = con.execute("SELECT COUNT(*) FROM edges").fetchone()[0]
        last = con.execute("SELECT MAX(created_at) FROM memories").fetchone()[0]
        return {
            "memories_total": int(row["total"] or 0),
            "memories_active": int(row["active"] or 0),
            "memories_cold": int(row["cold"] or 0),
            "memories_archived": int(row["archived"] or 0),
            "edges": int(edges or 0),
            "last_write": last,
            "source": "local snapshot",
        }
    finally:
        con.close()


def api_snapshot(limit: int = 0) -> dict:
    con = db()
    try:
        sql, params = _memory_select(limit)
        rows = con.execute(sql, params).fetchall()
        ids = {str(row["id"]) for row in rows}
        edges = []
        for edge in con.execute(
            "SELECT src_id, dst_id, relation, COALESCE(weight,1) weight FROM edges"
        ):
            src = str(edge["src_id"])
            dst = str(edge["dst_id"])
            if src in ids and dst in ids and src != dst:
                edges.append({
                    "src_id": src,
                    "dst_id": dst,
                    "source": src,
                    "target": dst,
                    "relation": edge["relation"],
                    "weight": float(edge["weight"] or 1),
                })
        memories = []
        cluster_counts: dict[str, int] = {}
        for row in rows:
            item = dict(row)
            key = cluster_key(item.pop("source_ref", None), item.pop("source_type", None), item.get("kind"))
            item["cluster"] = key
            item["cluster_label"] = CLUSTER_LABELS.get(key, "OTHER")
            cluster_counts[key] = cluster_counts.get(key, 0) + 1
            memories.append(item)
        counts = con.execute(
            "SELECT COUNT(*) total,"
            " SUM(state='active') active,"
            " SUM(state='cold') cold,"
            " SUM(state='archived') archived"
            " FROM memories"
        ).fetchone()
        kinds = {
            str(row[0]): int(row[1])
            for row in con.execute(
                "SELECT kind, COUNT(*) FROM memories"
                " WHERE state IN ('active','cold') GROUP BY kind"
            )
        }
        sleep_pending = con.execute(
            "SELECT COUNT(*) FROM sleep_proposals WHERE status='proposed'"
        ).fetchone()[0]
        sleep_runs = []
        try:
            for row in con.execute(
                "SELECT run_id,status,started_at,completed_at,episodes_scanned,"
                " applied_changes FROM sleep_runs ORDER BY started_at DESC LIMIT 5"
            ):
                sleep_runs.append({
                    "run_id": row["run_id"],
                    "status": row["status"],
                    "started_at": row["started_at"],
                    "finished_at": row["completed_at"],
                    "episodes": int(row["episodes_scanned"] or 0),
                    "changes": int(row["applied_changes"] or 0),
                })
        except sqlite3.Error:
            sleep_runs = []
        cutoff = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
        lifecycle = []
        try:
            for row in con.execute(
                "SELECT to_state, created_at FROM lifecycle_events"
                " WHERE created_at >= ? ORDER BY created_at DESC LIMIT 5000",
                (cutoff,),
            ):
                lifecycle.append({
                    "to_state": row["to_state"],
                    "created_at": row["created_at"],
                })
        except sqlite3.Error:
            lifecycle = []
        latency = []
        try:
            for row in con.execute(
                "SELECT prepare_ms FROM recall_runs WHERE prepare_ms IS NOT NULL"
                " ORDER BY created_at DESC LIMIT 500"
            ):
                if row["prepare_ms"] is not None:
                    latency.append(float(row["prepare_ms"]))
        except sqlite3.Error:
            latency = []
        active_recallable = int(counts["active"] or 0) + int(counts["cold"] or 0)
        return {
            "generated_at": now_iso(),
            "memories": memories,
            "edges": edges,
            "total": active_recallable,
            "stats": {
                "memories": int(counts["total"] or 0),
                "active_recallable_memories": active_recallable,
                "nodes": len(memories),
                "edges": len(edges),
                "active": int(counts["active"] or 0),
                "cold": int(counts["cold"] or 0),
                "archived": int(counts["archived"] or 0),
                "sleep_proposals": int(sleep_pending or 0),
                "kinds": kinds,
            },
            "clusters": [
                {
                    "key": key,
                    "label": CLUSTER_LABELS.get(key, "OTHER"),
                    "count": cluster_counts[key],
                }
                for key in CLUSTER_ORDER
                if key in cluster_counts
            ],
            "sleep_runs": sleep_runs,
            "lifecycle_events": lifecycle,
            "recall_summary": {"p95_prepare_ms": _p95(latency), "samples": len(latency)},
            "thresholds": {
                "dreamStaleHours": 30,
                "slowLatencyMs": 150,
                "pruneWindowDays": 7,
            },
        }
    finally:
        con.close()


def _fts_query(q: str) -> str:
    tokens = [token for token in re.findall(r"[A-Za-z0-9_]+", q) if len(token) > 1]
    if not tokens:
        return ""
    return " AND ".join('"' + token.replace('"', '""') + '"' for token in tokens[:8])


def api_memories(q: str, limit: int = 40) -> dict:
    con = db()
    try:
        rows = None
        if q:
            match = _fts_query(q)
            if match:
                try:
                    rows = con.execute(
                        "SELECT m.id, m.kind, substr(m.content,1,220) preview, m.state,"
                        " m.importance, m.trust, m.source_ref, m.source_type"
                        " FROM memory_fts f JOIN memories m ON m.id = f.memory_id"
                        " WHERE memory_fts MATCH ? AND m.state IN ('active','cold')"
                        " ORDER BY bm25(memory_fts), COALESCE(m.importance,0) DESC LIMIT ?",
                        (match, limit),
                    ).fetchall()
                except sqlite3.Error:
                    rows = None
            if rows is None:
                rows = con.execute(
                    "SELECT id, kind, substr(content,1,220) preview, state, importance, trust,"
                    " source_ref, source_type"
                    " FROM memories WHERE state IN ('active','cold') AND content LIKE ?"
                    " ORDER BY COALESCE(importance,0) DESC LIMIT ?",
                    (f"%{q}%", limit),
                ).fetchall()
        else:
            rows = con.execute(
                "SELECT id, kind, substr(content,1,220) preview, state, importance, trust,"
                " source_ref, source_type"
                " FROM memories WHERE state IN ('active','cold')"
                " ORDER BY COALESCE(importance,0) DESC LIMIT ?",
                (limit,),
            ).fetchall()
        memories = []
        for row in rows:
            item = dict(row)
            key = cluster_key(item.pop("source_ref", None), item.pop("source_type", None), item.get("kind"))
            item["cluster"] = key
            memories.append(item)
        return {
            "query": q,
            "count": len(memories),
            "memories": memories,
            "generated_at": now_iso(),
        }
    finally:
        con.close()


def api_memory(memory_id: str) -> dict:
    con = db()
    try:
        row = con.execute(
            "SELECT id, kind, substr(content,1,420) AS content, state, importance,"
            " strength, confidence, used_count, validated_count, confirmed_count,"
            " last_used_at, pinned, source_ref, source_type, created_at"
            " FROM memories WHERE id=?",
            (memory_id,),
        ).fetchone()
        if row is None:
            raise KeyError("unknown memory")
        item = dict(row)
        key = cluster_key(item.pop("source_ref", None), item.pop("source_type", None), item.get("kind"))
        item["cluster"] = key
        item["cluster_label"] = CLUSTER_LABELS.get(key, "OTHER")
        return item
    finally:
        con.close()


def api_pulse() -> dict:
    con = db()
    try:
        counts = con.execute(
            "SELECT COUNT(*) total,"
            " SUM(state='active') active,"
            " SUM(state='cold') cold,"
            " SUM(state='archived') archived"
            " FROM memories"
        ).fetchone()
        now = datetime.now(timezone.utc)
        start = now - timedelta(hours=40)
        buckets = [0] * 40
        try:
            for row in con.execute(
                "SELECT created_at FROM access_log WHERE created_at >= ?",
                (start.isoformat(),),
            ):
                try:
                    stamp = datetime.fromisoformat(str(row["created_at"]).replace("Z", "+00:00"))
                except ValueError:
                    continue
                hours = (now - stamp).total_seconds() / 3600.0
                if 0 <= hours < 40:
                    index = 39 - int(hours)
                    if 0 <= index < 40:
                        buckets[index] += 1
        except sqlite3.Error:
            pass
        peak = max(buckets) if buckets else 0
        if peak > 0:
            buckets = [min(4, int(round(value / peak * 4))) for value in buckets]
        return {
            "schema_version": 1,
            "observed_at": now.isoformat(),
            "status": {
                "memories": {
                    "active": int(counts["active"] or 0),
                    "cold": int(counts["cold"] or 0),
                    "archived": int(counts["archived"] or 0),
                    "other": 0,
                }
            },
            "buckets": buckets,
        }
    finally:
        con.close()


def api_sources() -> dict:
    return collector_module.status()


def _json_body(handler: BaseHTTPRequestHandler) -> dict:
    length = int(handler.headers.get("Content-Length") or 0)
    if length <= 0 or length > 65_536:
        raise ValueError("request body is missing or too large")
    raw = handler.rfile.read(length)
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("request body must be JSON") from exc
    if not isinstance(payload, dict):
        raise ValueError("request body must be a JSON object")
    return payload


class DbWatcher(threading.Thread):
    """Turn new rows in the snapshot into live events, without agent changes."""

    daemon = True

    def __init__(self, path: Path, bus: "LiveBus") -> None:
        super().__init__(name="cortex-db-watcher", daemon=True)
        self.path = path
        self.bus = bus
        self.stop_event = threading.Event()
        self.seq = 0
        self.last_memory = ""
        self.last_edge = ""
        self.last_lifecycle = 0

    def _next(self) -> int:
        self.seq += 1
        return self.seq

    def _emit(self, event: str, **fields) -> None:
        payload = {
            "schema_version": 1,
            "trace_id": "db",
            "span_id": "db",
            "seq": self._next(),
            "ts": int(datetime.now(timezone.utc).timestamp() * 1000),
            "event": event,
            "memory_ids": [],
            "edge": None,
            "score": None,
            "latency_ms": None,
            "query_hash": None,
            "session_id": None,
        }
        payload.update(fields)
        self.bus.publish(payload)

    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(f"file:{self.path}?mode=ro", uri=True, timeout=3)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA busy_timeout=3000")
        return con

    def _prime(self) -> None:
        con = self._connect()
        try:
            self.last_memory = (con.execute("SELECT MAX(created_at) FROM memories").fetchone()[0] or "")
            self.last_edge = (con.execute("SELECT MAX(created_at) FROM edges").fetchone()[0] or "")
            self.last_lifecycle = int(con.execute("SELECT COALESCE(MAX(event_id),0) FROM lifecycle_events").fetchone()[0] or 0)
        finally:
            con.close()

    def poll(self) -> None:
        con = self._connect()
        try:
            rows = con.execute(
                "SELECT id, kind, source_ref, source_type, importance, created_at"
                " FROM memories WHERE created_at > ? ORDER BY created_at LIMIT 20",
                (self.last_memory,),
            ).fetchall()
            for row in rows:
                self.last_memory = max(self.last_memory, str(row["created_at"] or ""))
                self._emit(
                    "write.commit",
                    memory_ids=[str(row["id"])],
                    kind=str(row["kind"] or "semantic"),
                    cluster=cluster_key(row["source_ref"], row["source_type"], row["kind"]),
                    score=row["importance"],
                )

            rows = con.execute(
                "SELECT src_id, dst_id, relation, created_at FROM edges"
                " WHERE created_at > ? ORDER BY created_at LIMIT 20",
                (self.last_edge,),
            ).fetchall()
            for row in rows:
                self.last_edge = max(self.last_edge, str(row["created_at"] or ""))
                self._emit(
                    "link.create",
                    memory_ids=[str(row["src_id"]), str(row["dst_id"])],
                    edge={
                        "src_id": str(row["src_id"]),
                        "dst_id": str(row["dst_id"]),
                        "relation": str(row["relation"] or "related"),
                    },
                )

            rows = con.execute(
                "SELECT event_id, memory_id, from_state, to_state FROM lifecycle_events"
                " WHERE event_id > ? ORDER BY event_id LIMIT 20",
                (self.last_lifecycle,),
            ).fetchall()
            for row in rows:
                self.last_lifecycle = max(self.last_lifecycle, int(row["event_id"]))
                if str(row["to_state"] or "") not in {"archived", "cold"}:
                    continue
                self._emit(
                    "prune.apply" if str(row["to_state"]) == "archived" else "archive",
                    memory_ids=[str(row["memory_id"])],
                    from_state=str(row["from_state"] or ""),
                    to_state=str(row["to_state"] or ""),
                )
        finally:
            con.close()

    def run(self) -> None:
        try:
            self._prime()
        except Exception:
            return
        while not self.stop_event.wait(1.0):
            try:
                self.poll()
            except Exception:
                continue


class QuietServer(ThreadingHTTPServer):
    """Keep dropped browser connections out of the app log."""

    def handle_error(self, request, client_address):
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionResetError, BrokenPipeError)):
            return
        super().handle_error(request, client_address)


def _token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class Handler(BaseHTTPRequestHandler):
    server_version = "CortexMac/2.0"

    def log_message(self, fmt, *args):  # keep the log quiet; the app has its own state
        pass

    def _json(self, code, payload):
        body = json.dumps(payload, ensure_ascii=True).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _file(self, path: Path):
        try:
            data = path.read_bytes()
        except OSError:
            self._json(404, {"error": "not found", "path": str(path)})
            return
        self.send_response(200)
        self.send_header("Content-Type", MIME.get(path.suffix, "application/octet-stream"))
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def _authorized(self, params: dict) -> bool:
        if not APP_TOKEN:
            return True
        header = self.headers.get("Authorization") or ""
        scheme, _, token = header.partition(" ")
        if scheme.casefold() == "bearer":
            candidate = token.strip()
            for expected in (APP_TOKEN, LIVE_TOKEN):
                if expected and hmac.compare_digest(candidate, expected):
                    return True
        cookie = self.headers.get("Cookie") or ""
        for part in cookie.split(";"):
            name, _, value = part.strip().partition("=")
            if name == "cortex_token" and hmac.compare_digest(value, _token_digest(APP_TOKEN)):
                return True
        supplied = (params.get("token", [""])[0] or "").strip()
        return bool(supplied) and hmac.compare_digest(supplied, APP_TOKEN)

    def _set_auth_cookie(self, path: str) -> None:
        self.send_response(302)
        self.send_header(
            "Set-Cookie",
            f"cortex_token={_token_digest(APP_TOKEN)}; Path=/; HttpOnly; SameSite=Strict; Max-Age=2592000",
        )
        self.send_header("Location", path)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _origin_ok(self) -> bool:
        origin = self.headers.get("Origin")
        if not origin:
            return True
        host = (self.headers.get("Host") or "").strip()
        allowed = {
            f"http://127.0.0.1:{PORT}",
            f"http://localhost:{PORT}",
        }
        if host:
            allowed.add(f"http://{host}")
            allowed.add(f"https://{host}")
        return origin in allowed

    def _stream_events(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        subscriber = LIVE.subscribe()
        try:
            self.wfile.write(b"retry: 2000\n\n")
            self.wfile.flush()
            while True:
                try:
                    event = subscriber.get(timeout=15)
                except queue.Empty:
                    self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
                    continue
                body = json.dumps(event, ensure_ascii=True, separators=(",", ":"))
                self.wfile.write(("data: " + body + "\n\n").encode())
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            LIVE.unsubscribe(subscriber)

    def do_GET(self):  # noqa: N802
        parsed = urlparse(self.path)
        path, params = parsed.path, parse_qs(parsed.query)
        try:
            if path in ("/", "/index.html", "/brain", "/brain/", "/brain.html"):
                if APP_TOKEN:
                    supplied = (params.get("token", [""])[0] or "").strip()
                    if supplied and hmac.compare_digest(supplied, APP_TOKEN):
                        self._set_auth_cookie(path)
                        return
                    if not self._authorized(params):
                        self._json(401, {"error": "token required"})
                        return
                target = STATIC / ("brain.html" if "brain" in path else "index.html")
                self._file(target)
                return
            if path.startswith("/api/") and not self._authorized(params):
                self._json(401, {"error": "unauthorized"})
                return
            if path == "/api/summary":
                self._json(200, api_summary())
                return
            if path == "/api/snapshot":
                try:
                    limit = int(params.get("limit", ["0"])[0])
                except ValueError:
                    limit = 0
                self._json(200, api_snapshot(limit))
                return
            if path == "/api/pulse":
                self._json(200, api_pulse())
                return
            if path == "/api/sources":
                self._json(200, api_sources())
                return
            if path == "/api/memories":
                try:
                    limit = int(params.get("limit", ["40"])[0])
                except ValueError:
                    limit = 40
                self._json(200, api_memories((params.get("q", [""])[0] or "").strip(), limit))
                return
            if path == "/api/prune/preview":
                memory_id = (params.get("id", [""])[0] or "").strip()
                if not memory_id:
                    self._json(400, {"error": "id is required"})
                    return
                self._json(200, prune_module.preview(memory_id))
                return
            if path == "/api/prune/verify":
                run_id = (params.get("run_id", [""])[0] or "").strip()
                if not run_id:
                    self._json(400, {"error": "run_id is required"})
                    return
                self._json(200, prune_module.verify(run_id))
                return
            if path == "/api/sandbox":
                self._json(200, prune_module.status())
                return
            if path == "/api/events/stream":
                self._stream_events()
                return
            if path == "/api/events/replay":
                try:
                    since = int(params.get("since", ["0"])[0]) or None
                except ValueError:
                    since = None
                self._json(200, {"schema_version": 1, "events": LIVE.replay(since, 500)})
                return
            if path == "/api/live":
                self._json(200, {"schema_version": 1, "events": LIVE.count()})
                return
            if path == "/api/memory":
                memory_id = (params.get("id", [""])[0] or "").strip()
                if not memory_id:
                    self._json(400, {"error": "id is required"})
                    return
                try:
                    self._json(200, api_memory(memory_id))
                except KeyError:
                    self._json(404, {"error": "unknown memory"})
                return
            if path == "/api/health":
                try:
                    con = db()
                    con.execute("SELECT 1 FROM memories LIMIT 1").fetchone()
                    con.close()
                    payload = {"ok": True, "db": str(DB_PATH)}
                except sqlite3.Error as exc:
                    payload = {"ok": False, "error": str(exc)}
                payload["collector"] = collector_module.health()
                payload["sandbox"] = prune_module.health()
                self._json(200 if payload["ok"] else 500, payload)
                return
            if not path.startswith("/api/"):
                rel = path[len("/static/"):] if path.startswith("/static/") else path.lstrip("/")
                target = (STATIC / rel).resolve()
                if target.is_file() and STATIC.resolve() in target.parents:
                    self._file(target)
                    return
            self._json(404, {"error": "not found", "path": path})
        except prune_module.PruneUnavailable as exc:
            self._json(503, {"error": str(exc), "kind": "prune_unavailable"})
        except prune_module.PruneNotFound as exc:
            self._json(404, {"error": str(exc), "kind": "prune_not_found"})
        except ValueError as exc:
            self._json(400, {"error": str(exc)})
        except sqlite3.Error as exc:
            self._json(500, {"error": f"database: {exc}"})
        except Exception as exc:  # noqa: BLE001 - a broken endpoint must not kill the app
            self._json(500, {"error": f"{type(exc).__name__}: {exc}"})

    def do_POST(self):  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        params = parse_qs(parsed.query)
        if not self._origin_ok():
            self._json(403, {"error": "origin not allowed"})
            return
        if path.startswith("/api/") and not self._authorized(params):
            self._json(401, {"error": "unauthorized"})
            return
        try:
            if path == "/api/prune":
                body = _json_body(self)
                if body.get("confirm") is not True:
                    raise ValueError('prune requires an explicit {"confirm": true}')
                run_id = body.get("run_id")
                candidate_ids = body.get("candidate_ids")
                if not isinstance(run_id, str) or not run_id.strip():
                    raise ValueError("run_id is required")
                if not isinstance(candidate_ids, list) or not all(
                    isinstance(value, str) for value in candidate_ids
                ):
                    raise ValueError("candidate_ids must be a list of memory ids")
                self._json(200, prune_module.apply(run_id.strip(), candidate_ids))
                return
            if path == "/api/events":
                body = _json_body(self)
                if body.get("schema_version") != 1 or not isinstance(body.get("event"), str):
                    raise ValueError("event payload must carry schema_version 1 and an event name")
                forbidden = {"content", "query", "text", "preview", "message", "body"}
                if forbidden.intersection(body):
                    raise ValueError("live events must not carry memory or query text")
                LIVE.publish(body)
                self._json(202, {"ok": True, "events": LIVE.count()})
                return
            if path == "/api/sources/sync":
                started = collector_module.trigger()
                self._json(202, {"ok": True, "started": bool(started)})
                return
            self._json(404, {"error": "not found", "path": path})
        except prune_module.PruneUnavailable as exc:
            self._json(503, {"error": str(exc), "kind": "prune_unavailable"})
        except prune_module.PruneNotFound as exc:
            self._json(404, {"error": str(exc), "kind": "prune_not_found"})
        except ValueError as exc:
            self._json(400, {"error": str(exc)})
        except Exception as exc:  # noqa: BLE001
            self._json(500, {"error": f"{type(exc).__name__}: {exc}"})


def _write_live_discovery() -> None:
    try:
        LIVE_DISCOVERY.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "url": f"http://127.0.0.1:{PORT}/api/events",
            "token": LIVE_TOKEN,
            "pid": os.getpid(),
        }
        temp = LIVE_DISCOVERY.with_suffix(".tmp")
        temp.write_text(json.dumps(payload), encoding="utf-8")
        os.chmod(temp, 0o600)
        os.replace(temp, LIVE_DISCOVERY)
    except OSError:
        pass


def _cleanup_live_discovery() -> None:
    try:
        data = json.loads(LIVE_DISCOVERY.read_text(encoding="utf-8"))
        if int(data.get("pid") or 0) == os.getpid():
            LIVE_DISCOVERY.unlink(missing_ok=True)
    except (OSError, ValueError):
        pass


def main() -> None:
    global _LOCK_HANDLE
    configure()
    if HOST not in {"127.0.0.1", "localhost", "::1"} and not APP_TOKEN:
        raise SystemExit(
            "refusing to expose Cortex without CORTEX_APP_TOKEN; "
            "bind 127.0.0.1 or set a token"
        )
    LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    _LOCK_HANDLE = open(LOCK_PATH, "w")
    try:
        fcntl.flock(_LOCK_HANDLE, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print(f"cortex is already running; lock held at {LOCK_PATH}", flush=True)
        return
    _write_live_discovery()
    atexit.register(_cleanup_live_discovery)
    watcher = DbWatcher(DB_PATH, LIVE)
    watcher.start()
    if not DB_PATH.is_file():
        raise SystemExit(f"no database at {DB_PATH}")
    if not (STATIC / "index.html").is_file():
        raise SystemExit(f"no app at {STATIC}")
    prune_module.warmup_async()
    collector_module.start()
    server = QuietServer((HOST, PORT), Handler)
    server.daemon_threads = True
    print(
        f"cortex app on http://{HOST}:{PORT}/  db={DB_PATH}  static={STATIC}",
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        collector_module.stop()
        server.server_close()


configure()

if __name__ == "__main__":
    main()
