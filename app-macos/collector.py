"""The app as collector: watch the Mac's own databases and stage proposals.

The old launchd export job tarred the databases and pushed them to the VPS.  It
had a minimal PATH, no proof of arrival, and printed SENT after a failed scp.
This module replaces it with a thread in the app server:

  * a symlink farm points ``macos_ingest`` at the live databases;
  * the staging database keeps a ROWID watermark, so re-runs import 0;
  * the state file records counts, timestamps and error types only — never
    message text;
  * Full Disk Access is the single permission the app needs.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

HOME = Path.home()
INTERVAL_SECONDS = int(os.environ.get("CORTEX_COLLECTOR_INTERVAL", "900"))
PROGRESS_WRITE_SECONDS = 2.0

SOURCE_META = {
    "messages": {"label": "IMESSAGE", "stale_after_hours": 24},
    "notes": {"label": "NOTES", "stale_after_hours": 168},
    "reminders": {"label": "REMINDERS", "stale_after_hours": 168},
    "safari_history": {"label": "SAFARI", "stale_after_hours": 48},
    "mail": {"label": "MAIL", "stale_after_hours": 72},
}

_STATE_PATH = Path("collector-state.json")
_STAGING_DB = Path("staging.db")
_SOURCE_ROOT = Path("sources")
_PORT = 8787
_LOCK = threading.RLock()
_STATE: dict[str, Any] | None = None
_THREAD: threading.Thread | None = None
_STOP = threading.Event()
_WAKE = threading.Event()
_RUNNING = False
_LAST_FINGERPRINT: dict[str, Any] | None = None
_LAST_PROGRESS_WRITE = 0.0
_RUN_TOTALS: dict[str, int] = {}


def configure(*, state_path: str | Path, staging_db: str | Path, source_root: str | Path, port: int = 8787) -> None:
    global _STATE_PATH, _STAGING_DB, _SOURCE_ROOT, _PORT
    _STATE_PATH = Path(state_path).expanduser()
    _STAGING_DB = Path(staging_db).expanduser()
    _SOURCE_ROOT = Path(source_root).expanduser()
    _PORT = int(port)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _age_hours(stamp: str | None) -> float | None:
    if not stamp:
        return None
    try:
        then = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    except ValueError:
        return None
    return round((datetime.now(timezone.utc) - then).total_seconds() / 3600.0, 1)


def _read_state_file() -> dict[str, Any] | None:
    try:
        raw = _STATE_PATH.read_text(encoding="utf-8")
    except OSError:
        return None
    try:
        value = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


def _write_state() -> None:
    global _LAST_PROGRESS_WRITE
    with _LOCK:
        state = dict(_STATE or {})
    state["updated_at"] = _now()
    _STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = _STATE_PATH.with_name(f".{_STATE_PATH.name}.{os.getpid()}.tmp")
    try:
        tmp.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(tmp, _STATE_PATH)
        _LAST_PROGRESS_WRITE = time.time()
    except OSError:
        try:
            tmp.unlink()
        except OSError:
            pass


def _empty_source(name: str) -> dict[str, Any]:
    meta = SOURCE_META[name]
    return {
        "label": meta["label"],
        "status": "pending",
        "last_run": None,
        "rows_seen": 0,
        "rows_new": 0,
        "proposals": 0,
        "note": "",
        "stale_after_hours": meta["stale_after_hours"],
        "error": "",
    }


def _initial_state() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "running": False,
        "status": "starting",
        "last_run": None,
        "next_run_at": None,
        "interval_seconds": INTERVAL_SECONDS,
        "last_error": "",
        "blocked": False,
        "staged_total": 0,
        "backfill": {},
        "sources": {name: _empty_source(name) for name in SOURCE_META},
    }


def _load_state() -> dict[str, Any]:
    global _STATE
    with _LOCK:
        if _STATE is not None:
            return _STATE
        disk = _read_state_file()
        _STATE = disk if disk else _initial_state()
        for name in SOURCE_META:
            _STATE.setdefault("sources", {}).setdefault(name, _empty_source(name))
        return _STATE


def _set_state(**changes: Any) -> None:
    state = _load_state()
    with _LOCK:
        state.update(changes)
        _STATE = state
    _write_state()


def _source_paths() -> dict[str, Path]:
    library = HOME / "Library"
    paths = {
        "messages": library / "Messages" / "chat.db",
        "safari_history": library / "Safari" / "History.db",
        "notes": library / "Group Containers" / "group.com.apple.notes" / "NoteStore.sqlite",
        "contacts": library / "Application Support" / "AddressBook" / "AddressBook-v22.abcddb",
        "mail": None,
    }
    mail_root = library / "Mail"
    if mail_root.is_dir():
        candidates = sorted(mail_root.glob("V*/MailData/Envelope Index"))
        if candidates:
            paths["mail"] = candidates[-1]
    return paths


def _prepare_sources() -> None:
    """Create the filenames ``macos_ingest`` expects."""
    _SOURCE_ROOT.mkdir(parents=True, exist_ok=True)
    paths = _source_paths()
    wanted = {
        "messages.db": paths["messages"],
        "safari_history.db": paths["safari_history"],
        "notes.db": paths["notes"],
        "contacts.db": paths["contacts"],
        "mail_envelope_V10.db": paths["mail"],
    }
    for name, target in wanted.items():
        link = _SOURCE_ROOT / name
        try:
            if link.is_symlink() or link.exists():
                link.unlink()
        except OSError:
            pass
        if target is not None:
            try:
                link.symlink_to(target)
            except OSError:
                pass
    reminders = HOME / "Library" / "Group Containers" / "group.com.apple.reminders" / "Container_v1" / "Stores"
    if reminders.is_dir():
        for index, path in enumerate(sorted(reminders.glob("Data-*.sqlite"))):
            link = _SOURCE_ROOT / f"reminders_store_{index}.db"
            try:
                if link.is_symlink() or link.exists():
                    link.unlink()
                link.symlink_to(path)
            except OSError:
                continue


def _fingerprint() -> dict[str, Any]:
    paths = _source_paths()
    out: dict[str, Any] = {}
    for name, path in paths.items():
        if path is None:
            out[name] = None
            continue
        try:
            stat = path.stat()
            entry = {"size": stat.st_size, "mtime_ns": stat.st_mtime_ns}
            wal = Path(str(path) + "-wal")
            if wal.exists():
                wstat = wal.stat()
                entry["wal"] = [wstat.st_size, wstat.st_mtime_ns]
            out[name] = entry
        except OSError:
            out[name] = "unreadable"
    return out


def _progress(_source: str, payload: dict[str, Any]) -> None:
    state = _load_state()
    with _LOCK:
        source = state["sources"].setdefault("messages", _empty_source("messages"))
        source["status"] = "running"
        source["rows_seen"] = int(payload.get("rows_seen") or 0)
        source["rows_new"] = int(payload.get("rows_new") or 0)
        source["proposals"] = int(payload.get("proposals") or 0)
        source["current_rowid"] = int(payload.get("current_rowid") or 0)
        state["running"] = True
        state["status"] = "collecting"
        state["backfill"] = {
            "current_rowid": int(payload.get("current_rowid") or 0),
            **_RUN_TOTALS,
        }
    if time.time() - _LAST_PROGRESS_WRITE >= PROGRESS_WRITE_SECONDS:
        _write_state()


def _chat_totals() -> dict[str, int]:
    path = HOME / "Library" / "Messages" / "chat.db"
    if not path.is_file():
        return {}
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
        try:
            row = con.execute("SELECT COUNT(*), MAX(ROWID) FROM message").fetchone()
        finally:
            con.close()
        return {"rows_total": int(row[0] or 0), "max_rowid": int(row[1] or 0)}
    except sqlite3.Error:
        return {}


def _staged_total() -> int:
    if not _STAGING_DB.is_file():
        return 0
    try:
        con = sqlite3.connect(f"file:{_STAGING_DB}?mode=ro", uri=True, timeout=5)
        try:
            return int(con.execute("SELECT COUNT(*) FROM memory_creation_proposals").fetchone()[0])
        finally:
            con.close()
    except sqlite3.Error:
        return 0


def _watermark() -> int:
    if not _STAGING_DB.is_file():
        return 0
    try:
        con = sqlite3.connect(f"file:{_STAGING_DB}?mode=ro", uri=True, timeout=5)
        try:
            row = con.execute(
                "SELECT last_rowid FROM ingest_watermarks WHERE source='messages'"
            ).fetchone()
            return int(row[0] or 0) if row else 0
        finally:
            con.close()
    except sqlite3.Error:
        return 0


def _is_permission_error(message: str) -> bool:
    lowered = str(message).casefold()
    return any(
        needle in lowered
        for needle in (
            "authorization denied",
            "operation not permitted",
            "unable to open database file",
            "not authorized",
            "permission denied",
        )
    )


def _apply_stats(stats: list[Any]) -> None:
    state = _load_state()
    now = _now()
    blocked = False
    with _LOCK:
        for stat in stats:
            name = str(getattr(stat, "source", ""))
            if name not in SOURCE_META:
                if name.startswith("reminders:"):
                    name = "reminders"
                else:
                    continue
            item = state["sources"].setdefault(name, _empty_source(name))
            errors = [str(error) for error in (getattr(stat, "errors", []) or [])]
            note = str(getattr(stat, "note", "") or "")
            status = "ok"
            if errors:
                status = "blocked" if any(_is_permission_error(error) for error in errors) else "error"
                blocked = blocked or status == "blocked"
            elif note == "missing snapshot file":
                status = "missing"
            item.update({
                "status": status,
                "last_run": now,
                "rows_seen": int(getattr(stat, "rows_seen", 0) or 0),
                "rows_new": int(getattr(stat, "rows_new", 0) or 0),
                "proposals": int(getattr(stat, "proposals", 0) or 0),
                "note": note,
                "error": "; ".join(errors)[:300],
            })
        state["running"] = False
        state["last_run"] = now
        state["blocked"] = blocked
        state["status"] = "blocked" if blocked else "ok"
        state["last_error"] = (
            "Full Disk Access is required for the app's Python binary. "
            "Open System Settings → Privacy & Security → Full Disk Access and add it."
            if blocked
            else ""
        )
        state["staged_total"] = _staged_total()
        state["backfill"] = {
            "current_rowid": _watermark(),
            **_chat_totals(),
        }
        state["next_run_at"] = (
            datetime.now(timezone.utc) + timedelta(seconds=INTERVAL_SECONDS)
        ).isoformat()
    _write_state()


def run_once(*, force: bool = False, reason: str = "schedule") -> bool:
    global _RUNNING, _LAST_FINGERPRINT, _RUN_TOTALS
    with _LOCK:
        if _RUNNING:
            return False
        _RUNNING = True
    started = _now()
    try:
        _set_state(running=True, status="collecting", last_started=started)
        _prepare_sources()
        fingerprint = _fingerprint()
        if not force and _LAST_FINGERPRINT == fingerprint:
            _set_state(
                running=False,
                status="ok",
                last_run=_now(),
                next_run_at=(datetime.now(timezone.utc) + timedelta(seconds=INTERVAL_SECONDS)).isoformat(),
            )
            return True
        _LAST_FINGERPRINT = fingerprint
        _RUN_TOTALS = _chat_totals()
        from cortex.macos_ingest.pipeline import IngestRunner

        runner = IngestRunner(
            _SOURCE_ROOT,
            db_path=_STAGING_DB,
            apply=True,
            batch_size=2000,
            progress=_progress,
        )
        with runner as ingest:
            stats = ingest.run()
        _apply_stats(stats)
        return True
    except Exception as exc:  # noqa: BLE001 - the collector must never kill the server
        blocked = _is_permission_error(str(exc))
        state = _load_state()
        with _LOCK:
            for name in SOURCE_META:
                if state["sources"][name].get("status") in {"pending", "running"}:
                    state["sources"][name]["status"] = "blocked" if blocked else "error"
                    state["sources"][name]["error"] = f"{type(exc).__name__}: {str(exc)[:300]}"
            state["running"] = False
            state["status"] = "blocked" if blocked else "error"
            state["last_error"] = (
                "Full Disk Access is required for the app's Python binary. "
                "Open System Settings → Privacy & Security → Full Disk Access and add it."
                if blocked
                else f"{type(exc).__name__}: {str(exc)[:300]}"
            )
            state["blocked"] = blocked
            state["next_run_at"] = (
                datetime.now(timezone.utc) + timedelta(seconds=INTERVAL_SECONDS)
            ).isoformat()
        _write_state()
        return False
    finally:
        with _LOCK:
            _RUNNING = False


def _loop() -> None:
    # Give the server a moment to bind before the first database read.
    if _STOP.wait(1.0):
        return
    run_once(force=True, reason="startup")
    while not _STOP.is_set():
        _WAKE.wait(INTERVAL_SECONDS)
        if _STOP.is_set():
            return
        forced = _WAKE.is_set()
        _WAKE.clear()
        run_once(force=forced, reason="trigger" if forced else "schedule")


def start() -> None:
    global _THREAD
    with _LOCK:
        if _THREAD is not None and _THREAD.is_alive():
            return
        state = _load_state()
        if state.get("status") == "starting":
            _write_state()
    _THREAD = threading.Thread(target=_loop, name="cortex-collector", daemon=True)
    _THREAD.start()


def stop() -> None:
    _STOP.set()
    _WAKE.set()


def trigger() -> bool:
    _WAKE.set()
    return True


def health() -> dict[str, Any]:
    state = _load_state()
    return {
        "status": state.get("status"),
        "running": bool(state.get("running")),
        "last_run": state.get("last_run"),
        "last_error": state.get("last_error") or "",
        "staged_total": state.get("staged_total", 0),
    }


def status() -> dict[str, Any]:
    state = _load_state()
    sources = []
    with _LOCK:
        items = dict(state.get("sources") or {})
    for name in SOURCE_META:
        item = dict(items.get(name) or _empty_source(name))
        age = _age_hours(item.get("last_run"))
        stale_after = float(item.get("stale_after_hours") or 24)
        item["age_hours"] = age
        item["stale"] = (
            item.get("status") not in {"ok", "running"}
            or age is None
            or age > stale_after
        )
        sources.append(item)
    return {
        "sources": sorted(sources, key=lambda entry: entry["label"]),
        "collector": {
            "running": bool(state.get("running")),
            "status": state.get("status"),
            "last_run": state.get("last_run"),
            "next_run_at": state.get("next_run_at"),
            "last_error": state.get("last_error") or "",
            "blocked": bool(state.get("blocked")),
            "staged_total": int(state.get("staged_total") or 0),
            "backfill": state.get("backfill") or {},
            "interval_seconds": INTERVAL_SECONDS,
        },
        "generated_at": _now(),
    }
