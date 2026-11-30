#!/usr/bin/env python3
"""Cortex app for macOS: serves the UI over a local snapshot and reports collector state.

Two jobs, one process:
  * the window you look at  — static app + read-only JSON API over cortex.db
  * the local collector     — reports what it has ingested and when, so the app can
                              say "3 sources fresh, 1 stale" instead of pretending

Everything binds 127.0.0.1. The database is opened read-only; the app can never
mutate the brain, and applying a prune stays a separate, deliberate action.
"""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HOME = Path.home()
APP_DIR = Path(os.environ.get("CORTEX_APP_DIR", HOME / "Cortex"))
STATIC = Path(os.environ.get("CORTEX_APP_STATIC", APP_DIR / "app")).expanduser()
DB_PATH = Path(os.environ.get("CORTEX_APP_DB", APP_DIR / "cortex.db")).expanduser()
STATE_PATH = Path(os.environ.get("CORTEX_APP_STATE", APP_DIR / "collector-state.json")).expanduser()
HOST = "127.0.0.1"
PORT = int(os.environ.get("CORTEX_APP_PORT", "8787"))
MIME = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
        ".js": "text/javascript; charset=utf-8", ".json": "application/json",
        ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon"}


def db() -> sqlite3.Connection:
    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, timeout=5)
    con.row_factory = sqlite3.Row
    return con


def api_summary() -> dict:
    con = db()
    try:
        row = con.execute(
            "SELECT COUNT(*) total,"
            " SUM(state='active') active,"
            " SUM(state='cold') cold,"
            " SUM(state='archived') archived"
            " FROM memories").fetchone()
        edges = con.execute("SELECT COUNT(*) FROM edges").fetchone()[0]
        last = con.execute("SELECT MAX(created_at) FROM memories").fetchone()[0]
        return {"memories_total": row["total"], "memories_active": row["active"],
                "memories_cold": row["cold"], "memories_archived": row["archived"],
                "edges": edges, "last_write": last, "source": "local snapshot"}
    finally:
        con.close()


def api_snapshot(limit: int = 200) -> dict:
    con = db()
    try:
        rows = con.execute(
            "SELECT id, kind, content, state, importance, strength, confidence,"
            " used_count, validated_count, confirmed_count, last_used_at, pinned"
            " FROM memories WHERE state IN ('active','cold')"
            " ORDER BY (COALESCE(importance,0) * COALESCE(strength,0.5)) DESC LIMIT ?",
            (limit,)).fetchall()
        ids = [r["id"] for r in rows]
        edges = []
        if ids:
            marks = ",".join("?" * len(ids))
            for e in con.execute(
                    f"SELECT src_id, dst_id, relation, COALESCE(weight,1) weight FROM edges"
                    f" WHERE src_id IN ({marks}) AND dst_id IN ({marks}) LIMIT 2500",
                    ids + ids):
                edges.append({"src_id": e["src_id"], "dst_id": e["dst_id"],
                              "source": e["src_id"], "target": e["dst_id"],
                              "relation": e["relation"], "weight": e["weight"]})
        total = con.execute("SELECT COUNT(*) FROM memories WHERE state IN ('active','cold')").fetchone()[0]
        return {"generated_at": datetime.now(timezone.utc).isoformat(),
                "memories": [dict(r) for r in rows], "edges": edges,
                "total": total,
                "stats": {"memories": total, "nodes": len(rows), "edges": len(edges)}}
    finally:
        con.close()


def api_memories(q: str, limit: int = 40) -> dict:
    con = db()
    try:
        if q:
            rows = con.execute(
                "SELECT id, kind, substr(content,1,220) preview, state, importance, trust"
                " FROM memories WHERE state IN ('active','cold') AND content LIKE ?"
                " ORDER BY COALESCE(importance,0) DESC LIMIT ?", (f"%{q}%", limit)).fetchall()
        else:
            rows = con.execute(
                "SELECT id, kind, substr(content,1,220) preview, state, importance, trust"
                " FROM memories WHERE state IN ('active','cold')"
                " ORDER BY COALESCE(importance,0) DESC LIMIT ?", (limit,)).fetchall()
        return {"query": q, "count": len(rows), "memories": [dict(r) for r in rows],
                "generated_at": datetime.now(timezone.utc).isoformat()}
    finally:
        con.close()


def api_sources() -> dict:
    """What the local collector has pulled, and when — the app's honesty panel."""
    if not STATE_PATH.is_file():
        return {"sources": [], "note": "collector has not run yet"}
    try:
        state = json.loads(STATE_PATH.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        return {"sources": [], "error": f"{type(exc).__name__}: {exc}"}
    now = datetime.now(timezone.utc)
    out = []
    for name, info in (state.get("sources") or {}).items():
        last = info.get("last_run")
        age_h = None
        if last:
            try:
                age_h = round((now - datetime.fromisoformat(last.replace("Z", "+00:00"))).total_seconds() / 3600, 1)
            except ValueError:
                age_h = None
        out.append({"name": name, "rows": info.get("rows", 0), "last_run": last,
                    "age_hours": age_h, "stale": (age_h is None or age_h > 24),
                    "note": info.get("note", "")})
    return {"sources": sorted(out, key=lambda s: s["name"]), "generated_at": now.isoformat()}


class Handler(BaseHTTPRequestHandler):
    server_version = "CortexMac/1.0"

    def log_message(self, fmt, *args):  # keep the log quiet; the app has its own state
        pass

    def _json(self, code, payload):
        body = json.dumps(payload).encode()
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
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):  # noqa: N802
        parsed = urlparse(self.path)
        path, params = parsed.path, parse_qs(parsed.query)
        try:
            if path in ("/", "/index.html"):
                self._file(STATIC / "index.html"); return
            if path == "/api/summary":
                self._json(200, api_summary()); return
            if path == "/api/snapshot":
                self._json(200, api_snapshot()); return
            if path == "/api/sources":
                self._json(200, api_sources()); return
            if path == "/api/memories":
                try:
                    limit = int(params.get("limit", ["40"])[0])
                except ValueError:
                    limit = 40
                self._json(200, api_memories((params.get("q", [""])[0] or "").strip(), limit)); return
            if path == "/api/health":
                try:
                    con = db(); con.execute("SELECT 1 FROM memories LIMIT 1").fetchone(); con.close()
                    self._json(200, {"ok": True, "db": str(DB_PATH)})
                except sqlite3.Error as exc:
                    self._json(500, {"ok": False, "error": str(exc)})
                return
            if not path.startswith("/api/"):
                rel = path[len("/static/"):] if path.startswith("/static/") else path.lstrip("/")
                target = (STATIC / rel).resolve()
                if target.is_file() and STATIC.resolve() in target.parents:
                    self._file(target); return
            self._json(404, {"error": "not found", "path": path})
        except sqlite3.Error as exc:
            self._json(500, {"error": f"database: {exc}"})
        except Exception as exc:  # noqa: BLE001 - a broken endpoint must not kill the app
            self._json(500, {"error": f"{type(exc).__name__}: {exc}"})


def main() -> None:
    if not DB_PATH.is_file():
        raise SystemExit(f"no database at {DB_PATH}")
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"cortex app on http://{HOST}:{PORT}/  db={DB_PATH}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
