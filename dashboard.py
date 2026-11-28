"""Local Cortex dashboard with authenticated, auditable memory reviews."""

from __future__ import annotations

import base64
import binascii
import gzip
import hmac
import json
import os
import re
import shutil
import subprocess
import threading
import time
import webbrowser
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from . import jev, jev_live
from .autojudge import AutoJudge, AutoJudgeConfig
from .benchmarking import (
    DASHBOARD_BENCHMARK_QUERIES,
    DASHBOARD_BENCHMARK_SIZES,
    DASHBOARD_BENCHMARK_SUITE,
    DASHBOARD_BENCHMARK_VERSION,
    run_dashboard_benchmark,
)
from . import phone_surface  # (#159) phone-first surface
from .dashboard_auth import DashboardAuth, SESSION_COOKIE
from .evaluation import (
    REAL_HISTORY_MIN_CASES,
    REAL_HISTORY_SUITE,
    REAL_HISTORY_VERSION,
    HistoryCase,
    compare_real_history,
)
from .research import (
    create_prospective_item,
    generate_summary_candidates,
    review_summary_candidate,
    set_recall_experiment,
    start_sleep_apply_trial,
    undo_sleep_apply_trial,
    update_prospective_item,
)
from .review_copilot import (
    ReviewCopilot,
    ReviewCopilotConfig,
    ReviewCopilotError,
    ReviewCopilotUnavailable,
)
from .brain_mechanics import brain_mechanics_config
from .retrieval import MemoryRetriever
from .relevance_pruning import run_adaptive_pruning
from .sleep import SleepConfig, run_sleep
from .store import CortexStore, utc_now


DEFAULT_SLEEP_SCHEDULE = "Nightly · 03:00–05:00 local window"


def _sleep_schedule_status() -> dict[str, object]:
    """Read the installed systemd timer without making the dashboard depend on it."""

    status: dict[str, object] = {
        "source": "bundled systemd timer",
        "schedule": os.environ.get("CORTEX_SLEEP_SCHEDULE_LABEL", DEFAULT_SLEEP_SCHEDULE),
        "active": None,
        "enabled": None,
        "next_run": os.environ.get("CORTEX_SLEEP_NEXT_RUN") or None,
        "last_trigger": None,
        # This tile used to ask systemd about `cortex-sleep.timer`, a unit that does not exist, in the
        # user scope - so it reported inactive/disabled/never for a scheduler that was running fine,
        # and read identically whether the dream was healthy or dead. The real unit is the system
        # timer `cortex-dream.timer`.
        "detail": "Nightly at 04:15 local time with up to 5 minutes of randomized delay; missed runs catch up.",
    }
    systemctl = shutil.which("systemctl")
    if not systemctl:
        status["source"] = "bundled schedule"
        status["detail"] += " Live timer state is unavailable on this host."
        return status
    try:
        result = subprocess.run(
            [
                systemctl,
                "show",
                "cortex-dream.timer",
                "--property=ActiveState",
                "--property=UnitFileState",
                "--property=NextElapseUSecRealtime",
                "--property=LastTriggerUSec",
            ],
            capture_output=True,
            check=False,
            text=True,
            timeout=2,
        )
    except (OSError, subprocess.SubprocessError):
        status["detail"] += " The installed timer could not be queried."
        return status
    if result.returncode != 0:
        status["detail"] += " The timer is not installed for this dashboard user."
        return status
    values = {}
    for line in result.stdout.splitlines():
        key, separator, value = line.partition("=")
        if separator:
            values[key] = value.strip()
    status.update(
        {
            "source": "live systemd timer",
            "active": values.get("ActiveState") == "active",
            "enabled": values.get("UnitFileState") == "enabled",
            "next_run": values.get("NextElapseUSecRealtime") or status["next_run"],
            "last_trigger": values.get("LastTriggerUSec") or None,
        }
    )
    return status


def _basic_auth_valid(header: str | None, username: str, password: str) -> bool:
    if not header or not header.startswith("Basic "):
        return False
    try:
        decoded = base64.b64decode(header[6:], validate=True).decode("utf-8")
        supplied_user, supplied_password = decoded.split(":", 1)
    except (ValueError, UnicodeDecodeError):
        return False
    return hmac.compare_digest(supplied_user, username) and hmac.compare_digest(supplied_password, password)


def _basic_credentials(header: str | None) -> tuple[str, str] | None:
    if not header or not header.startswith("Basic "):
        return None
    try:
        decoded = base64.b64decode(header[6:], validate=True).decode("utf-8")
        if ":" not in decoded:
            return None
        username, password = decoded.split(":", 1)
        return username, password
    except (ValueError, UnicodeDecodeError, binascii.Error):
        return None


def _truthy_env(name: str) -> bool:
    return os.environ.get(name, "").strip().casefold() in {"1", "true", "yes", "on"}


# Opt-in detail for GET /api/snapshot?include=... . The default snapshot omits
# it; "all" restores the complete pre-2026-09-29 shape.
SNAPSHOT_INCLUDES = frozenset({"why_recalled", "traces"})


def _snapshot_includes(values: list[str]) -> frozenset[str]:
    """Parse ``include`` query values; unknown names are ignored."""

    requested = {
        part.strip().casefold()
        for value in values
        for part in str(value).split(",")
        if part.strip()
    }
    if "all" in requested:
        return SNAPSHOT_INCLUDES
    return frozenset(requested & SNAPSHOT_INCLUDES)


def _data_version(store: CortexStore) -> list[int]:
    """A cheap fingerprint that changes whenever the database changes.

    ``PRAGMA data_version`` moves when *another* connection commits (the
    auto-judge service, Sleep, Hermes); ``total_changes`` covers writes made
    through this dashboard's own connection. Both together let the browser
    poll a few integers instead of re-downloading the full snapshot.
    """
    with store._lock:
        external = int(store._conn.execute("PRAGMA data_version").fetchone()[0])
        own = int(store._conn.total_changes)
    return [external, own]


def _jev_live_payload(
    store: CortexStore,
    log_path: Path | None,
    *,
    since: int | None,
    identity: str | None,
    limit: int = 100,
) -> dict[str, object]:
    """Events for the Live Jev view: a tail on first load, then a resume."""
    events, offset, current_identity, reset = jev_live.read_event_batch(
        log_path,
        offset=since,
        expected_identity=identity,
        limit=max(1, min(int(limit), 500)),
    )
    return {
        "log_available": current_identity is not None,
        "identity": current_identity,
        "offset": offset,
        "events": jev_live.enrich_events(store, events),
        "summary": jev_live.summarize(events),
        "reset": reset or (since is not None and offset < since),
    }


def _jev_engine_status() -> dict[str, object]:
    """Which passes run on Jev, and the code-owned thresholds they use."""

    def engine(name: str) -> str:
        value = os.environ.get(name, "chat").strip().casefold()
        return value if value in {"chat", "jev"} else "chat"

    settings = jev.JevSettings.from_env()
    return {
        "admission": engine("CORTEX_AUTO_JUDGE_ENGINE"),
        "links": engine("CORTEX_AUTO_JUDGE_LINK_ENGINE"),
        "pruning": engine("CORTEX_AUTO_JUDGE_PRUNE_ENGINE"),
        "model": settings.model,
        "log_path": str(settings.decision_log) if settings.decision_log else None,
        "question_sets": {
            "admission": jev.QUESTION_SET_VERSION,
            "links": jev.LINK_QUESTION_SET_VERSION,
            "pruning": jev.PRUNING_QUESTION_SET_VERSION,
        },
        "thresholds": {
            "paths": [
                {"label": jev.DEFAULT_ADMIT_PATH.label, "applies_to": "default",
                 "admit": jev.DEFAULT_ADMIT_PATH.admit, "reject": jev.DEFAULT_ADMIT_PATH.reject,
                 "audit": jev.DEFAULT_ADMIT_PATH.audit},
                *[
                    {"label": path.label, "applies_to": key, "admit": path.admit,
                     "reject": path.reject, "audit": path.audit}
                    for key, path in jev.ADMISSION_PATHS.items()
                ],
            ],
            "link_gate": settings.link_threshold,
            "max_links_per_item": settings.max_links_per_item,
            "prune_keep_useful": jev.PRUNE_KEEP_USEFUL,
            "prune_keep_foundational": jev.PRUNE_KEEP_FOUNDATIONAL,
            "prune_harmful": jev.PRUNE_HARMFUL,
        },
        "dashboard_prune_runs": _jev_prune_runs_enabled(),
    }


def _jev_log_size() -> int:
    path = jev_live.decision_log_path()
    try:
        return int(path.stat().st_size) if path is not None else 0
    except OSError:
        return 0


def _jev_prune_runs_enabled() -> bool:
    """Starting a Jev pruning pass from the browser sends memory content to the
    Jev provider, so it needs its own explicit opt-in on top of reviews."""
    return os.environ.get("CORTEX_DASHBOARD_JEV_RUNS", "").strip().casefold() in {
        "1", "true", "yes", "on",
    }


JEV_ADMISSION_DEFAULT_LIMIT = 25
JEV_ADMISSION_MAX_LIMIT = 100


def _pending_creation_count(store: CortexStore) -> int:
    """Read-only count of pending memory-creation proposals."""
    try:
        with store._lock:
            row = store._conn.execute(
                "SELECT COUNT(*) FROM memory_creation_proposals WHERE status='pending'"
            ).fetchone()
        return int(row[0]) if row else 0
    except Exception:
        return 0


def _make_jev_admission_runner(
    store: CortexStore,
    *,
    jev_call: Any = None,
    jev_settings: jev.JevSettings | None = None,
) -> tuple[Any, Any]:
    """Build the dashboard's decisions-only Jev admission runner.

    Same shape as the pruning lab (lock + one daemon thread + runtime dict),
    but it only asks Jev and logs content-free decisions for the Live Jev room.
    It never writes to the database; applying stays in the review workflow.
    Returns ``(start_jev_admission, jev_admission_status)``.
    """
    jev_admission_lock = threading.RLock()
    jev_admission_job: dict[str, threading.Thread | None] = {"thread": None}
    jev_admission_stop = threading.Event()
    jev_admission_runtime: dict[str, object] = {
        "status": "idle",
        "mode": "decisions_only",
        "started_at": None,
        "completed_at": None,
        "limit": None,
        "offset": 0,
        "unjudged_only": False,
        "run_ref": None,
        "queued_ids": [],
        "stop_requested": False,
        "judged": 0,
        "total": 0,
        "pending": None,
        "engine_used": None,
        "engine_note": None,
        "report": None,
        "error": None,
    }

    def jev_admission_status() -> dict[str, object]:
        with jev_admission_lock:
            return json.loads(json.dumps(jev_admission_runtime, default=str))

    def progress(done: int = 0, total: int = 0) -> None:
        """Judge progress: ``progress(done, total)`` between pages."""
        with jev_admission_lock:
            jev_admission_runtime.update(
                {"judged": int(done or 0), "total": int(total or 0)}
            )

    def run_jev_admission(limit: int, offset: int, unjudged_only: bool) -> None:
        try:
            config = replace(
                AutoJudgeConfig.from_env(),
                enabled=True,
                engine="jev",
                links_enabled=False,
                jev_links=False,
                jev_fallback=False,
            )
            judge = AutoJudge(config, jev_call=jev_call, jev_settings=jev_settings)
            with jev_admission_lock:
                jev_admission_runtime["run_ref"] = judge._run_ref
            exclude = None
            if unjudged_only:
                log_path = (
                    jev_settings.decision_log if jev_settings is not None else jev_live.decision_log_path()
                )
                exclude = jev_live.fresh_verdict_ids(store, log_path)
            report = judge.judge_pending_decisions_only(
                store,
                limit=limit,
                offset=offset,
                progress=progress,
                exclude_ids=exclude,
                should_stop=jev_admission_stop.is_set,
            )
            with jev_admission_lock:
                jev_admission_runtime.update(
                    {
                        "status": "stopped" if report.get("stopped") else "completed",
                        "completed_at": utc_now(),
                        "judged": int(report.get("judged") or 0),
                        "total": int(report.get("total") or 0),
                        "pending": _pending_creation_count(store),
                        "engine_used": report.get("engine_used"),
                        "engine_note": report.get("engine_note"),
                        "report": report,
                    }
                )
        except Exception as error:
            with jev_admission_lock:
                jev_admission_runtime.update(
                    {"status": "failed", "completed_at": utc_now(), "error": str(error)[:300]}
                )

    def start_jev_admission(payload: dict[str, object]) -> dict[str, object]:
        try:
            raw_limit = payload.get("limit", JEV_ADMISSION_DEFAULT_LIMIT)
            raw_offset = payload.get("offset", 0)
            if isinstance(raw_limit, bool) or isinstance(raw_offset, bool):
                raise TypeError
            limit = max(1, min(int(raw_limit), JEV_ADMISSION_MAX_LIMIT))  # type: ignore[arg-type]
            offset = max(0, int(raw_offset))  # type: ignore[arg-type]
            unjudged_only = payload.get("unjudged_only", False)
            if not isinstance(unjudged_only, bool):
                raise TypeError
        except (TypeError, ValueError):
            return {"started": False, "error": "invalid admission parameters"}
        with jev_admission_lock:
            worker = jev_admission_job.get("thread")
            if worker and worker.is_alive():
                return {
                    "started": False,
                    "already_running": True,
                    "error": "a Jev admission run is already running",
                    "status": jev_admission_status(),
                }
            jev_admission_stop.clear()
            jev_admission_runtime.update(
                {"status": "running", "started_at": utc_now(), "completed_at": None,
                 "limit": limit, "offset": offset, "unjudged_only": unjudged_only,
                 "run_ref": None, "queued_ids": [], "stop_requested": False,
                 "judged": 0, "total": 0,
                 "pending": _pending_creation_count(store),
                 "engine_used": None, "engine_note": None,
                 "report": None, "error": None}
            )
            thread = threading.Thread(
                target=run_jev_admission, args=(limit, offset, unjudged_only), daemon=True
            )
            jev_admission_job["thread"] = thread
            thread.start()
        return {"started": True, "mode": "decisions_only", "status": jev_admission_status()}

    def stop_jev_admission() -> dict[str, object]:
        """Ask a running run to stop after the chunk in flight. Nothing is undone
        because nothing was written; judged decisions stay in the log."""
        with jev_admission_lock:
            worker = jev_admission_job.get("thread")
            if not (worker and worker.is_alive()):
                return {"stopping": False, "error": "no Jev admission run is running",
                        "status": jev_admission_status()}
            jev_admission_stop.set()
            jev_admission_runtime["stop_requested"] = True
        return {"stopping": True, "status": jev_admission_status()}

    start_jev_admission.job = jev_admission_job  # type: ignore[attr-defined]
    start_jev_admission.stop = stop_jev_admission  # type: ignore[attr-defined]
    return start_jev_admission, jev_admission_status


CREATION_BATCH_MAX_ITEMS = 100
_BATCH_ACTIONS = {"remember", "remember_edited", "evidence_only", "reject", "needs_context"}
_JEV_ACTIONS = {"remember", "reject", "defer", "needs_context"}
# Which operator actions count as agreeing with each Jev call.
_AGREES_WITH = {"remember": {"remember", "remember_edited"}, "reject": {"reject"}}


def _agreement_note(action: str, jev_action: object, run_ref: object) -> str:
    """Fixed, parseable reason text (``jev:<x> run:<ref> op:<outcome>``).

    Only allowlisted tokens reach the ledger: an unknown Jev action or a run
    reference that is not a short hex id is recorded as ``none``.
    """
    jev_value = str(jev_action or "").strip().casefold()
    jev_value = jev_value if jev_value in _JEV_ACTIONS else "none"
    ref = str(run_ref or "").strip().casefold()
    ref = ref if re.fullmatch(r"[0-9a-f]{6,32}|run[0-9]{1,6}", ref) else "none"
    if jev_value in _AGREES_WITH:
        outcome = "accepted" if action in _AGREES_WITH[jev_value] else "overrode"
    else:
        outcome = "decided"
    return f"jev:{jev_value} run:{ref} op:{outcome}"


def _apply_creation_batch(store: CortexStore, payload: dict[str, object], *, actor: str) -> dict[str, object]:
    """Apply an operator's explicit creation decisions, one transaction each.

    Every item goes through ``review_memory_creation`` (the single approval
    path, with its own undo row). A failed or skipped item never blocks the
    others and is reported with its error; nothing here decides anything the
    operator did not send.
    """
    items = payload.get("items")
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a non-empty list")
    if len(items) > CREATION_BATCH_MAX_ITEMS:
        raise ValueError(f"at most {CREATION_BATCH_MAX_ITEMS} items per batch")
    results: list[dict[str, object]] = []
    for raw in items:
        item = raw if isinstance(raw, dict) else {}
        proposal_id = str(item.get("proposal_id") or "")[:100]
        action = str(item.get("action") or "").strip().casefold()
        row: dict[str, object] = {"proposal_id": proposal_id, "action": action, "ok": False}
        if not proposal_id or action not in _BATCH_ACTIONS:
            row["error"] = "a proposal id and a valid action are required"
            results.append(row)
            continue
        try:
            result = store.review_memory_creation(
                proposal_id,
                action,
                edited_content=str(item["content"]) if item.get("content") is not None else None,
                reason_text=_agreement_note(action, item.get("jev_action"), item.get("run_ref")),
                actor=actor,
                decision_scope="item_only",
            )
        except ValueError as error:
            row["error"] = str(error)[:300]
            results.append(row)
            continue
        if result.get("status") == "skipped":
            row["error"] = "this proposal is no longer waiting for review"
        else:
            row.update(
                ok=True,
                review_id=result.get("review_id"),
                status=result.get("status"),
                memory_id=result.get("memory_id"),
                memory_created=bool(result.get("memory_created")),
            )
        results.append(row)
    applied = sum(1 for row in results if row["ok"])
    return {
        "success": applied == len(results),
        "applied": applied,
        "failed": len(results) - applied,
        "pending": _pending_creation_count(store),
        "results": results,
    }


def _auto_judge_snapshot(
    store: CortexStore, *, now: datetime | None = None
) -> dict[str, object]:
    """Query the Cortex DB for auto-judge analytics and decision history."""
    current = now or datetime.now(timezone.utc)
    cutoff = (current.astimezone(timezone.utc).date() - timedelta(days=14)).isoformat()
    conn = store._conn
    data: dict[str, object] = {
        "config": {},
        "summary": {},
        "recent_decisions": [],
        "proposals": {},
        "orphan_linking": {},
        "edges": {},
        "daily_decisions": [],
    }
    try:
        # Config from env
        data["config"] = {
            "enabled": bool(os.environ.get("CORTEX_AUTO_JUDGE_ENABLED", "0") in ("1", "true", "True")),
            "model": os.environ.get("CORTEX_AUTO_JUDGE_MODEL", "not set"),
            "brain_mechanics_model": os.environ.get(
                "CORTEX_BRAIN_MECHANICS_MODEL",
                os.environ.get("CORTEX_AUTO_JUDGE_MODEL", "not set"),
            ),
            "brain_mechanics_timeout_seconds": os.environ.get(
                "CORTEX_BRAIN_MECHANICS_TIMEOUT_SECONDS",
                os.environ.get("CORTEX_AUTO_JUDGE_TIMEOUT_SECONDS", "45"),
            ),
            "endpoint": os.environ.get("CORTEX_AUTO_JUDGE_ENDPOINT", "not set"),
            "links_enabled": bool(os.environ.get("CORTEX_AUTO_JUDGE_LINKS_ENABLED", "0") in ("1", "true", "True")),
            "consolidation_enabled": os.environ.get("CORTEX_AUTO_JUDGE_CONSOLIDATE", "false"),
            "pruning_enabled": os.environ.get("CORTEX_AUTO_JUDGE_PRUNE", "false"),
            "reconsolidation_enabled": os.environ.get("CORTEX_AUTO_JUDGE_RECONSOLIDATE", "false"),
            "schemas_enabled": os.environ.get("CORTEX_AUTO_JUDGE_SCHEMAS", "false"),
            "weight_tuning_enabled": os.environ.get("CORTEX_AUTO_JUDGE_TUNE_WEIGHTS", "false"),
            "lability_minutes": os.environ.get("CORTEX_LABILITY_WINDOW_MINUTES", "30"),
        }
        # Summary stats
        summary = dict(conn.execute("""
            SELECT
                COUNT(CASE WHEN action='remember' THEN 1 END) AS remembered,
                COUNT(CASE WHEN action='reject' THEN 1 END) AS rejected,
                COUNT(CASE WHEN action='evidence_only' THEN 1 END) AS evidence_only,
                COUNT(*) AS total
            FROM operator_review_decisions
            WHERE actor LIKE 'cortex-auto-judge%'
        """).fetchone())
        summary["deferred"] = conn.execute("""
            SELECT COUNT(*) FROM memory_creation_proposals
            WHERE status='pending' OR status='needs_context'
        """).fetchone()[0]
        data["summary"] = dict(summary)

        # Recent decisions
        recent = conn.execute("""
            SELECT review_id, item_type, action, decision_scope, created_at, reason_text
            FROM operator_review_decisions
            WHERE actor LIKE 'cortex-auto-judge%'
            ORDER BY created_at DESC LIMIT 20
        """).fetchall()
        data["recent_decisions"] = [
            {
                "review_id": r[0],
                "item_type": r[1],
                "action": r[2],
                "scope": r[3],
                "created_at": r[4],
                "reason": (r[5] or "")[:120],
            }
            for r in recent
        ]

        # Proposal pipeline funnel
        funnel = dict(conn.execute("""
            SELECT
                COUNT(*) AS total,
                COUNT(CASE WHEN status='pending' THEN 1 END) AS pending,
                COUNT(CASE WHEN status='needs_context' THEN 1 END) AS needs_context,
                COUNT(CASE WHEN status='remembered' THEN 1 END) AS remembered,
                COUNT(CASE WHEN status='rejected' THEN 1 END) AS rejected,
                COUNT(CASE WHEN status='evidence_only' THEN 1 END) AS evidence_only
            FROM memory_creation_proposals
        """).fetchone())
        data["proposals"] = dict(funnel)

        # Orphan linking stats
        total_memories = conn.execute("SELECT COUNT(*) FROM memories").fetchone()[0]
        total_edges = conn.execute("SELECT COUNT(*) FROM edges").fetchone()[0]
        orphans = conn.execute("""
            SELECT COUNT(*) FROM memories m
            WHERE m.id NOT IN (SELECT DISTINCT src_id FROM edges)
            AND m.id NOT IN (SELECT DISTINCT dst_id FROM edges)
        """).fetchone()[0]
        data["orphan_linking"] = {
            "total_memories": total_memories,
            "total_edges": total_edges,
            "orphan_memories": orphans,
            "linked_percentage": round((total_memories - orphans) / max(total_memories, 1) * 100, 1),
        }

        # Edge type breakdown
        edge_relations = conn.execute("""
            SELECT relation, COUNT(*) AS cnt
            FROM edges GROUP BY relation ORDER BY cnt DESC
        """).fetchall()
        data["edges"]["by_relation"] = {r[0]: r[1] for r in edge_relations}
        data["edges"]["total"] = total_edges

        # Daily decision counts (last 14 days)
        daily = conn.execute("""
            SELECT DATE(created_at) AS day, action, COUNT(*) AS cnt
            FROM operator_review_decisions
            WHERE actor LIKE 'cortex-auto-judge%'
              AND created_at >= ?
            GROUP BY DATE(created_at), action
            ORDER BY day
        """, (cutoff,)).fetchall()
        # Array triples [day, action, count]: the dashboard chart reads
        # positions, and raw sqlite Rows are not JSON-serializable --
        # json.dumps(default=str) would degrade them to opaque reprs.
        data["daily_decisions"] = [
            [str(row[0]), str(row[1]), int(row[2])] for row in daily
        ]

    except Exception as exc:
        data["_error"] = str(exc)
    return data


def _normalize_allowed_hosts(value: str) -> set[str]:
    """Parse a comma-separated ``Host`` allowlist, dropping ports and case.

    ``"127.0.0.1, LocalHost:8100, [::1]:9"`` -> ``{"127.0.0.1", "localhost",
    "[::1]"}``. An empty value yields an empty set, which disables enforcement.
    """

    normalized: set[str] = set()
    for entry in (value or "").split(","):
        host = entry.strip().casefold()
        if not host:
            continue
        # IPv6 literals keep their brackets: "[::1]:8100" -> "[::1]".
        host = host.split("]", 1)[0] + "]" if host.startswith("[") else host.split(":", 1)[0]
        if host:
            normalized.add(host)
    return normalized


_STATIC_CACHE = "public, max-age=86400"


def _dashboard_static(url_path: str) -> tuple[str, Path | None] | None:
    """Resolve a public split asset.

    ``/dashboard.css``, ``/dashboard.js``, and ``/vendor/<file>.js`` are served
    without authentication. Anything else returns None so the API router keeps
    its existing paths. A vendor path that escapes the directory, is not a
    single JavaScript file, or is missing still counts as this route and is
    answered with a plain 404.
    """

    root = Path(__file__).resolve().parent
    if url_path == "/dashboard.css":
        return ("text/css; charset=utf-8", root / "dashboard.css")
    if url_path == "/dashboard.js":
        return ("text/javascript; charset=utf-8", root / "dashboard.js")
    prefix = "/vendor/"
    if not url_path.startswith(prefix):
        return None
    name = url_path[len(prefix) :]
    vendor_root = (root / "vendor").resolve()
    safe_name = (
        bool(name)
        and name == Path(name).name
        and name.endswith(".js")
        and not name.startswith(".")
    )
    if not safe_name or ".." in name:
        return ("text/javascript; charset=utf-8", None)
    try:
        resolved = (vendor_root / name).resolve()
    except OSError:
        return ("text/javascript; charset=utf-8", None)
    if resolved.parent != vendor_root:
        return ("text/javascript; charset=utf-8", None)
    return ("text/javascript; charset=utf-8", resolved)


def serve_dashboard(db_path: str | Path, *, port: int = 8765, open_browser: bool = True) -> None:
    """Serve the dashboard on localhost until interrupted.

    Authentication is stored as a PBKDF2 password hash beside the Cortex
    database. Legacy CORTEX_DASHBOARD_USER/PASSWORD values seed the file once;
    subsequent password changes invalidate older signed sessions.
    """
    store = CortexStore(db_path)
    store.abandon_active_benchmarks()
    store.abandon_active_evaluations()
    html_path = Path(__file__).with_name("dashboard.html")
    html = html_path.read_bytes()
    public_assets = {
        "/phone": ("text/html; charset=utf-8", Path(__file__).with_name("phone.html").read_bytes()),
        "/favicon.svg": ("image/svg+xml", Path(__file__).with_name("favicon.svg").read_bytes()),
        "/favicon.ico": ("image/x-icon", Path(__file__).with_name("favicon.ico").read_bytes()),
        "/apple-touch-icon.png": ("image/png", Path(__file__).with_name("apple-touch-icon.png").read_bytes()),
    }
    auth_user = os.environ.get("CORTEX_DASHBOARD_USER", "")
    auth_password = os.environ.get("CORTEX_DASHBOARD_PASSWORD", "")
    auth_path = Path(
        os.environ.get("CORTEX_DASHBOARD_AUTH_FILE", str(Path(db_path).expanduser().parent / "dashboard-auth.json"))
    ).expanduser()
    auth = DashboardAuth(auth_path)
    if auth_user and auth_password:
        auth.ensure(auth_user, auth_password)
    # Authorization reads ``auth.configured`` live at each check (see Handler
    # below) and deliberately does NOT capture a boolean here: a dashboard that
    # starts before credentials exist must begin enforcing them the moment the
    # auth file appears, instead of staying open for the life of the process.
    reviews_enabled = os.environ.get("CORTEX_DASHBOARD_REVIEWS", "").strip().casefold() in {
        "1",
        "true",
        "yes",
        "on",
    }
    review_copilot = ReviewCopilot(ReviewCopilotConfig.from_env())
    failed_logins: dict[str, list[float]] = {}
    failed_logins_lock = threading.RLock()
    # Client IPs supplied by a reverse proxy (X-Forwarded-For / CF-Connecting-IP)
    # are only trusted when the direct peer is one of these configured proxies;
    # otherwise those headers are attacker-spoofable and would defeat the login
    # rate limiter. Empty by default -> always key on the real peer address.
    trusted_proxies = {
        ip.strip()
        for ip in os.environ.get("CORTEX_DASHBOARD_TRUSTED_PROXIES", "").split(",")
        if ip.strip()
    }
    # Host allowlist: DNS rebinding makes an attacker's page same-origin with
    # this server (their hostname resolves to 127.0.0.1), which defeats both the
    # same-origin policy and the `X-Cortex-Request` header the POST paths check —
    # the browser sends `Host: <attacker domain>` and the custom header is a
    # same-origin request from the page's point of view. Validating `Host` is the
    # defense. Enforcement is OPT-IN because a dashboard behind a reverse proxy
    # or tunnel legitimately receives its public hostname here; list every host
    # you serve, e.g. CORTEX_DASHBOARD_ALLOWED_HOSTS="127.0.0.1,localhost,brain.example.com".
    allowed_hosts = _normalize_allowed_hosts(os.environ.get("CORTEX_DASHBOARD_ALLOWED_HOSTS", ""))
    sleep_lock = threading.RLock()
    sleep_runtime: dict[str, object] = {
        "status": "idle",
        "phase": "waiting",
        "progress": 0,
        "message": "Ready for a user-started shadow review.",
        "started_at": None,
        "completed_at": None,
        "run_id": None,
        "steps": [],
        "report": None,
        "error": None,
    }
    sleep_job: dict[str, threading.Thread | None] = {"thread": None}
    benchmark_lock = threading.RLock()
    benchmark_job: dict[str, threading.Thread | None] = {"thread": None}
    evaluation_lock = threading.RLock()
    evaluation_job: dict[str, threading.Thread | None] = {"thread": None}
    schedule_cache: dict[str, object] = {"checked_at": 0.0, "value": None}
    refinery_lock = threading.RLock()
    refinery_job: dict[str, threading.Thread | None] = {"thread": None}
    refinery_runtime: dict[str, object] = {
        "status": "idle",
        "phase": "waiting",
        "progress": 0,
        "message": "No presentation rebuild is running.",
        "started_at": None,
        "completed_at": None,
        "error": None,
        "result": None,
    }

    jev_prune_lock = threading.RLock()
    jev_prune_job: dict[str, threading.Thread | None] = {"thread": None}
    jev_prune_runtime: dict[str, object] = {
        "status": "idle",
        "started_at": None,
        "completed_at": None,
        "report": None,
        "error": None,
    }

    def jev_prune_status() -> dict[str, object]:
        with jev_prune_lock:
            return json.loads(json.dumps(jev_prune_runtime, default=str))

    def run_jev_prune(threshold: float, max_candidates: int) -> None:
        try:
            config = brain_mechanics_config(AutoJudgeConfig.from_env())
            # The dashboard only ever proposes; applying stays a per-item action.
            report = run_adaptive_pruning(
                store,
                replace(config, enabled=True),
                relevance_threshold=threshold,
                max_candidates=max_candidates,
                apply=False,
                engine="jev",
            )
            with jev_prune_lock:
                jev_prune_runtime.update(
                    {"status": "completed", "completed_at": utc_now(), "report": report}
                )
        except Exception as error:
            with jev_prune_lock:
                jev_prune_runtime.update(
                    {"status": "failed", "completed_at": utc_now(), "error": str(error)[:300]}
                )

    def start_jev_prune(payload: dict[str, object]) -> dict[str, object]:
        try:
            threshold = max(0.0, min(float(payload.get("relevance_threshold", 0.25)), 1.0))
            max_candidates = max(1, min(int(payload.get("max_candidates", 20)), 50))
        except (TypeError, ValueError):
            return {"started": False, "error": "invalid pruning parameters"}
        with jev_prune_lock:
            worker = jev_prune_job.get("thread")
            if worker and worker.is_alive():
                return {"started": False, "error": "a Jev pruning pass is already running"}
            jev_prune_runtime.update(
                {"status": "running", "started_at": utc_now(), "completed_at": None,
                 "report": None, "error": None}
            )
            thread = threading.Thread(
                target=run_jev_prune, args=(threshold, max_candidates), daemon=True
            )
            jev_prune_job["thread"] = thread
            thread.start()
        return {"started": True, "mode": "shadow", "status": jev_prune_status()}

    # Decisions-only admission judging ("Run Jev on pending memories"): same
    # lock/daemon-thread shape as the pruning lab, never writes the database.
    start_jev_admission, jev_admission_status = _make_jev_admission_runner(store)
    stop_jev_admission = start_jev_admission.stop  # type: ignore[attr-defined]

    def refinery_rebuild_status() -> dict[str, object]:
        with refinery_lock:
            return json.loads(json.dumps(refinery_runtime, default=str))

    def refinery_rebuild_progress(update: dict[str, object]) -> None:
        with refinery_lock:
            refinery_runtime.update(
                {
                    "status": "running",
                    "phase": str(update.get("phase") or "rebuilding"),
                    "progress": int(update.get("progress") or 0),
                    "message": str(update.get("message") or "Rebuilding presentations."),
                }
            )

    def run_refinery_rebuild() -> None:
        try:
            result = store.rebuild_presentations(progress_callback=refinery_rebuild_progress)
            with refinery_lock:
                refinery_runtime.update(
                    {
                        "status": "completed",
                        "phase": "completed",
                        "progress": 100,
                        "message": (
                            f"Rebuilt {result.get('rebuilt', 0)} presentations. "
                            "Raw memory content was not changed."
                        ),
                        "completed_at": utc_now(),
                        "result": result,
                    }
                )
        except Exception as error:
            with refinery_lock:
                refinery_runtime.update(
                    {
                        "status": "failed",
                        "phase": "failed",
                        "progress": 100,
                        "message": "Presentation rebuild stopped before completing.",
                        "completed_at": utc_now(),
                        "error": str(error)[:300],
                    }
                )

    def sleep_schedule() -> dict[str, object]:
        now = time.monotonic()
        cached = schedule_cache.get("value")
        if isinstance(cached, dict) and now - float(schedule_cache.get("checked_at") or 0) < 60:
            return dict(cached)
        value = _sleep_schedule_status()
        schedule_cache.update({"checked_at": now, "value": value})
        return dict(value)

    def sleep_status() -> dict[str, object]:
        with sleep_lock:
            return json.loads(json.dumps(sleep_runtime, default=str))

    def sleep_progress(update: dict[str, object]) -> None:
        phase = str(update.get("phase") or "working")
        with sleep_lock:
            sleep_runtime.update(
                {
                    "status": "failed" if phase == "failed" else "completed" if phase == "completed" else "running",
                    "phase": phase,
                    "progress": int(update.get("progress") or 0),
                    "message": str(update.get("message") or "Sleep review is running."),
                    "run_id": update.get("run_id") or sleep_runtime.get("run_id"),
                }
            )
            steps = sleep_runtime.setdefault("steps", [])
            if isinstance(steps, list) and (not steps or steps[-1].get("phase") != phase):
                steps.append(
                    {
                        "phase": phase,
                        "progress": int(update.get("progress") or 0),
                        "message": str(update.get("message") or ""),
                        "at": utc_now(),
                    }
                )
                del steps[:-8]
            if update.get("report") is not None:
                sleep_runtime["report"] = update["report"]
            if update.get("error") is not None:
                sleep_runtime["error"] = str(update["error"])

    def run_dashboard_sleep() -> None:
        try:
            report = run_sleep(
                store,
                SleepConfig(mode="shadow", reflection_token_budget=0),
                progress_callback=sleep_progress,
            )
            with sleep_lock:
                sleep_runtime.update(
                    {
                        "status": "completed",
                        "phase": "completed",
                        "progress": 100,
                        "message": "Sleep review complete. Proposals are ready; no memory was changed.",
                        "completed_at": utc_now(),
                        "run_id": report.get("run_id"),
                        "report": report,
                    }
                )
        except Exception as error:
            with sleep_lock:
                sleep_runtime.update(
                    {
                        "status": "failed",
                        "phase": "failed",
                        "progress": 100,
                        "message": "Sleep stopped before the review completed.",
                        "completed_at": utc_now(),
                        "error": str(error)[:300],
                    }
                )

    def run_dashboard_benchmark_job(run_id: str) -> None:
        try:
            report = run_dashboard_benchmark(
                progress_callback=lambda update: store.update_benchmark_progress(
                    run_id,
                    phase=str(update.get("phase") or "running"),
                    progress=int(update.get("progress") or 0),
                    message=str(update.get("message") or "Benchmark is running."),
                )
            )
            store.complete_benchmark_run(run_id, report)
        except Exception as error:
            store.fail_benchmark_run(run_id, str(error))

    def run_private_evaluation_job(run_id: str, cases: list[HistoryCase]) -> None:
        try:
            report = compare_real_history(
                store.path,
                cases,
                progress_callback=lambda update: store.update_evaluation_progress(
                    run_id,
                    phase=str(update.get("phase") or "running"),
                    progress=int(update.get("progress") or 0),
                    message=str(update.get("message") or "Private evaluation is running."),
                ),
            )
            store.complete_evaluation_run(run_id, report)
        except Exception as error:
            store.fail_evaluation_run(run_id, str(error))


    class Handler(BaseHTTPRequestHandler):
        def _host_allowed(self) -> bool:
            """True when the request's ``Host`` header is acceptable.

            Rebinding defense (see ``allowed_hosts`` above): enforcement is
            active only when the operator configured an allowlist.
            """

            if not allowed_hosts:
                return True
            header = (self.headers.get("Host") or "").strip()
            host = (
                header.split("]", 1)[0] + "]"
                if header.startswith("[")
                else header.split(":", 1)[0]
            ).casefold()
            return host in allowed_hosts

        def do_HEAD(self) -> None:  # noqa: N802 - stdlib handler API
            parsed = urlparse(self.path)
            if not self._host_allowed():
                self._headers_only(HTTPStatus.FORBIDDEN, "application/json; charset=utf-8", 0)
                return
            static = _dashboard_static(parsed.path)
            if static is not None:
                self._serve_asset(static, write_body=False)
                return
            if parsed.path == "/":
                self._serve_html(write_body=False)
                return
            if parsed.path in public_assets:
                content_type, payload = public_assets[parsed.path]
                self._headers_only(HTTPStatus.OK, content_type, len(payload))
                return
            if parsed.path == "/api/auth/status":
                self._headers_only(HTTPStatus.OK, "application/json; charset=utf-8", 0)
                return
            if parsed.path in {
                "/api/snapshot", "/api/memory", "/api/trace", "/api/sleep/status",
                "/api/benchmark/status", "/api/evaluation/status",
                "/api/refinery/summary", "/api/refinery/items", "/api/refinery/shadow",
                "/api/recall-sets", "/api/auto-judge", "/api/scoring-health",
                "/api/attention-learning", "/api/semantic-consolidation",
                "/api/brain-mechanics", "/api/version", "/api/jev/live",
                "/api/jev/status", "/api/jev/queue",
            }:
                if not self._authorized(complete=True):
                    self._headers_only(HTTPStatus.UNAUTHORIZED, "application/json; charset=utf-8", 0)
                else:
                    self._headers_only(HTTPStatus.OK, "application/json; charset=utf-8", 0)
                return
            self._headers_only(HTTPStatus.NOT_FOUND, "application/json; charset=utf-8", 0)

        def do_GET(self) -> None:  # noqa: N802 - stdlib handler API
            parsed = urlparse(self.path)
            if not self._host_allowed():
                self._json(HTTPStatus.FORBIDDEN, {"error": "host not allowed"})
                return
            static = _dashboard_static(parsed.path)
            if static is not None:
                self._serve_asset(static, write_body=True)
                return
            if parsed.path == "/":
                self._serve_html(write_body=True)
                return
            if parsed.path in public_assets:
                content_type, payload = public_assets[parsed.path]
                self._send(HTTPStatus.OK, content_type, payload)
                return
            if parsed.path == "/api/auth/status":
                authenticated = self._authorized(complete=False)
                self._json(
                    HTTPStatus.OK,
                    {
                        "auth_enabled": auth.configured,
                        "authenticated": authenticated,
                        "must_change_password": (
                            auth.must_change_password() if authenticated and auth.configured else False
                        ),
                        "username": auth.username() if authenticated and auth.configured else "",
                    },
                )
                return
            if not self._require_auth(complete=True):
                return
            if parsed.path == "/api/phone":
                # Phone-first surface (#159): list, search, timeline, and one memory's neighbours.
                params = parse_qs(parsed.query)
                self._json(
                    HTTPStatus.OK,
                    phone_surface.payload(
                        store,
                        params.get("view", ["list"])[0],
                        query=params.get("query", [""])[0],
                        limit=int(params.get("limit", ["30"])[0] or 30),
                        kind=params.get("kind", [""])[0],
                        memory_id=params.get("memory_id", [""])[0],
                    ),
                )
                return
            if parsed.path == "/api/snapshot":
                snapshot = store.dashboard_snapshot()
                snapshot["review_writes_enabled"] = reviews_enabled
                snapshot["review_copilot"] = review_copilot.status()
                snapshot["sleep_runtime"] = sleep_status()
                snapshot["sleep_schedule"] = sleep_schedule()
                snapshot["auto_judge"] = _auto_judge_snapshot(store)
                self._json(HTTPStatus.OK, snapshot)
                return
            if parsed.path == "/api/sleep/status":
                self._json(HTTPStatus.OK, sleep_status())
                return
            if parsed.path == "/api/benchmark/status":
                self._json(HTTPStatus.OK, store.benchmark_snapshot())
                return
            if parsed.path == "/api/evaluation/status":
                self._json(HTTPStatus.OK, store.evaluation_snapshot())
                return
            if parsed.path == "/api/scoring-health":
                params = parse_qs(parsed.query)
                try:
                    report = store.scoring_health(
                        weeks=int(params.get("weeks", ["12"])[0]),
                        limit=int(params.get("limit", ["10000"])[0]),
                    )
                except ValueError as error:
                    self._json(HTTPStatus.BAD_REQUEST, {"error": str(error)})
                    return
                self._json(HTTPStatus.OK, report)
                return
            if parsed.path == "/api/attention-learning":
                params = parse_qs(parsed.query)
                try:
                    report = store.attention_learning_summary(
                        limit=int(params.get("limit", ["100"])[0]),
                    )
                except ValueError as error:
                    self._json(HTTPStatus.BAD_REQUEST, {"error": str(error)})
                    return
                self._json(HTTPStatus.OK, report)
                return
            if parsed.path == "/api/semantic-consolidation":
                params = parse_qs(parsed.query)
                try:
                    report = store.semantic_consolidation_snapshot(
                        limit=int(params.get("limit", ["100"])[0]),
                    )
                except ValueError as error:
                    self._json(HTTPStatus.BAD_REQUEST, {"error": str(error)})
                    return
                self._json(HTTPStatus.OK, report)
                return
            if parsed.path == "/api/brain-mechanics":
                self._json(
                    HTTPStatus.OK,
                    {
                        "semantic_consolidation": store.semantic_consolidation_snapshot(),
                        "adaptive_pruning": store.adaptive_pruning_snapshot(),
                        "scoring_weights": store.scoring_weight_snapshot(),
                        "adaptive_reconsolidation": (
                            store.adaptive_reconsolidation_snapshot()
                        ),
                        "schema_formation": store.schema_formation_snapshot(),
                    },
                )
                return
            if parsed.path == "/api/memory":
                raw_id = parse_qs(parsed.query).get("id", [""])[0]
                memory_id = store.resolve_id(raw_id)
                if not memory_id:
                    self._json(HTTPStatus.NOT_FOUND, {"error": "memory not found"})
                    return
                self._json(HTTPStatus.OK, store.explain(memory_id))
                return
            if parsed.path == "/api/trace":
                task_id = parse_qs(parsed.query).get("task_id", [""])[0][:120]
                if not task_id:
                    self._json(HTTPStatus.BAD_REQUEST, {"error": "task_id is required"})
                    return
                traces = store.memory_traces(limit=1, task_id=task_id)
                if not traces:
                    self._json(HTTPStatus.NOT_FOUND, {"error": "recall trace not found"})
                    return
                self._json(
                    HTTPStatus.OK,
                    {
                        "trace": traces[0],
                        "feedback": store.trace_memory_feedback(task_id),
                        "review_writes_enabled": reviews_enabled,
                    },
                )
                return
            if parsed.path == "/api/refinery/summary":
                summary = store.refinery_summary()
                summary["rebuild"] = refinery_rebuild_status()
                summary["review_writes_enabled"] = reviews_enabled
                self._json(HTTPStatus.OK, summary)
                return
            if parsed.path == "/api/refinery/items":
                params = parse_qs(parsed.query)
                try:
                    items = store.refinery_items(
                        view=params.get("view", ["readable"])[0],
                        limit=int(params.get("limit", ["60"])[0]),
                        offset=int(params.get("offset", ["0"])[0]),
                    )
                except ValueError as error:
                    self._json(HTTPStatus.BAD_REQUEST, {"error": str(error)})
                    return
                self._json(HTTPStatus.OK, items)
                return
            if parsed.path == "/api/refinery/shadow":
                params = parse_qs(parsed.query)
                query_text = params.get("q", [""])[0][:500]
                if not query_text.strip():
                    self._json(HTTPStatus.BAD_REQUEST, {"error": "q is required"})
                    return
                retriever = MemoryRetriever(store)
                self._json(HTTPStatus.OK, retriever.shadow_tiered_comparison(query_text))
                return
            if parsed.path == "/api/recall-sets":
                self._json(HTTPStatus.OK, {"recall_sets": store.recall_set_snapshot()})
                return
            if parsed.path == "/api/auto-judge":
                self._json(HTTPStatus.OK, _auto_judge_snapshot(store))
                return
            if parsed.path == "/api/version":
                self._json(
                    HTTPStatus.OK,
                    {
                        "version": _data_version(store),
                        "jev_log_size": _jev_log_size(),
                        "jev_prune": jev_prune_status(),
                        "jev_admission": jev_admission_status(),
                    },
                )
                return
            if parsed.path == "/api/jev/live":
                params = parse_qs(parsed.query)
                raw_since = params.get("since", [""])[0]
                identity = params.get("identity", [None])[0]
                try:
                    since = int(raw_since) if raw_since != "" else None
                    limit = int(params.get("limit", ["100"])[0])
                except ValueError:
                    self._json(HTTPStatus.BAD_REQUEST, {"error": "since and limit must be integers"})
                    return
                if since is not None and since < 0:
                    since = None
                self._json(
                    HTTPStatus.OK,
                    _jev_live_payload(
                        store,
                        jev_live.decision_log_path(),
                        since=since,
                        identity=identity,
                        limit=limit,
                    ),
                )
                return
            if parsed.path == "/api/jev/status":
                status = _jev_engine_status()
                status["prune_run"] = jev_prune_status()
                status["admission_run"] = jev_admission_status()
                status["pending_proposals"] = _pending_creation_count(store)
                status["review_writes_enabled"] = reviews_enabled
                self._json(HTTPStatus.OK, status)
                return
            if parsed.path == "/api/jev/queue":
                # Read-only join of Jev's verdicts onto the pending queue for
                # the Sort screen (its own mode=ro connection; no writes).
                queue = jev_live.sort_queue(store, jev_live.decision_log_path())
                queue["admission_run"] = jev_admission_status()
                queue["runs_enabled"] = _jev_prune_runs_enabled()
                queue["review_writes_enabled"] = reviews_enabled
                self._json(HTTPStatus.OK, queue)
                return
            self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})

        def do_POST(self) -> None:  # noqa: N802 - stdlib handler API
            parsed = urlparse(self.path)
            if not self._host_allowed():
                self._json(HTTPStatus.FORBIDDEN, {"error": "host not allowed"})
                return
            allowed_paths = {
                "/api/auth/login",
                "/api/auth/change-password",
                "/api/auth/logout",
                "/api/review/conflict",
                "/api/review/inference",
                "/api/review/copilot",
                "/api/review/proposal",
                "/api/review/creation",
                "/api/review/creation/batch",
                "/api/review/undo",
                "/api/policy/action",
                "/api/sleep/start",
                "/api/benchmark/start",
                "/api/evaluation/start",
                "/api/outcome/label",
                "/api/outcome/undo",
                "/api/memory/feedback",
                "/api/experiment/control",
                "/api/sleep/trial/start",
                "/api/sleep/trial/undo",
                "/api/summary/generate",
                "/api/summary/review",
                "/api/prospective/create",
                "/api/prospective/update",
                "/api/refinery/preview",
                "/api/refinery/action",
                "/api/refinery/undo",
                "/api/refinery/rebuild-presentations",
                "/api/recall-sets/preview",
                "/api/recall-sets/activate",
                "/api/recall-sets/switch",
                "/api/brain-mechanics/action",
                "/api/jev/prune/start",
                "/api/jev/admission/start",
                "/api/jev/admission/stop",
            }
            if parsed.path not in allowed_paths:
                self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
                return
            if self.headers.get("X-Cortex-Request") != "1":
                self._json(HTTPStatus.FORBIDDEN, {"error": "request verification failed"})
                return
            if parsed.path == "/api/auth/login":
                self._login()
                return
            needs_complete_auth = (
                parsed.path.startswith(
                    ("/api/review/", "/api/policy/", "/api/refinery/", "/api/recall-sets/")
                )
                or parsed.path in {
                    "/api/sleep/start", "/api/benchmark/start", "/api/evaluation/start",
                    "/api/outcome/label", "/api/outcome/undo", "/api/memory/feedback",
                    "/api/experiment/control",
                    "/api/sleep/trial/start", "/api/sleep/trial/undo", "/api/summary/generate",
                    "/api/summary/review", "/api/prospective/create", "/api/prospective/update",
                    "/api/brain-mechanics/action",
                    "/api/jev/prune/start",
                    "/api/jev/admission/start",
                    "/api/jev/admission/stop",
                }
            )
            if not self._require_auth(complete=needs_complete_auth):
                return
            if parsed.path == "/api/auth/logout":
                self._json(HTTPStatus.OK, {"success": True}, set_cookie=self._expired_cookie())
                return
            if parsed.path == "/api/auth/change-password":
                self._change_password()
                return
            if parsed.path == "/api/sleep/start":
                self._start_sleep()
                return
            if parsed.path == "/api/benchmark/start":
                self._start_benchmark()
                return
            if parsed.path == "/api/evaluation/start":
                self._start_evaluation()
                return
            if parsed.path in {"/api/outcome/label", "/api/outcome/undo"}:
                self._outcome_feedback(undo=parsed.path.endswith("/undo"))
                return
            if parsed.path == "/api/memory/feedback":
                self._memory_feedback()
                return
            if parsed.path.startswith(("/api/experiment/", "/api/sleep/trial/", "/api/summary/", "/api/prospective/")):
                self._research_action(parsed.path)
                return
            if parsed.path == "/api/refinery/preview":
                preview_payload = self._read_json()
                if preview_payload is None:
                    return
                try:
                    preview = store.refinery_preview(
                        str(preview_payload.get("kind") or ""),
                        str(preview_payload.get("memory_id") or ""),
                        target_role=(
                            str(preview_payload.get("target_role"))
                            if preview_payload.get("target_role")
                            else None
                        ),
                    )
                except ValueError as error:
                    self._json(HTTPStatus.BAD_REQUEST, {"error": str(error)})
                    return
                self._json(HTTPStatus.OK, {"success": True, "preview": preview})
                return
            if not reviews_enabled:
                self._json(HTTPStatus.FORBIDDEN, {"error": "guided review changes are disabled on this dashboard"})
                return
            if parsed.path == "/api/jev/prune/start":
                if not _jev_prune_runs_enabled():
                    self._json(
                        HTTPStatus.FORBIDDEN,
                        {"error": "Jev pruning runs from the dashboard are disabled (set CORTEX_DASHBOARD_JEV_RUNS=1)"},
                    )
                    return
                prune_payload = self._read_json()
                if prune_payload is None:
                    return
                started = start_jev_prune(prune_payload)
                self._json(HTTPStatus.ACCEPTED if started.get("started") else HTTPStatus.CONFLICT, started)
                return
            if parsed.path == "/api/jev/admission/start":
                if not _jev_prune_runs_enabled():
                    self._json(
                        HTTPStatus.FORBIDDEN,
                        {"error": "Jev admission runs from the dashboard are disabled (set CORTEX_DASHBOARD_JEV_RUNS=1)"},
                    )
                    return
                admission_payload = self._read_json()
                if admission_payload is None:
                    return
                started = start_jev_admission(admission_payload)
                if started.get("started"):
                    code = HTTPStatus.ACCEPTED
                elif started.get("already_running"):
                    code = HTTPStatus.CONFLICT
                else:
                    code = HTTPStatus.BAD_REQUEST
                self._json(code, started)
                return
            if parsed.path == "/api/jev/admission/stop":
                # Stopping only ever halts a decisions-only run between chunks;
                # it is gated like start so a read-only dashboard cannot poke it.
                stopped = stop_jev_admission()
                self._json(HTTPStatus.ACCEPTED if stopped.get("stopping") else HTTPStatus.CONFLICT, stopped)
                return
            payload = self._read_json()
            if payload is None:
                return
            try:
                actor = auth.username() if auth.configured else "local-operator"
                if parsed.path == "/api/review/copilot":
                    proposal_id = str(payload.get("proposal_id") or "")
                    raw_conversation = payload.get("conversation")
                    conversation = raw_conversation if isinstance(raw_conversation, list) else []
                    item = next(
                        (
                            row
                            for row in store.review_inbox_snapshot(limit=1000)["items"]
                            if row.get("proposal_id") == proposal_id
                        ),
                        None,
                    )
                    if not item:
                        raise ValueError("this proposal is no longer waiting for review")
                    try:
                        result = review_copilot.interpret(
                            item,
                            str(payload.get("operator_text") or ""),
                            conversation=conversation,
                        )
                    except ReviewCopilotUnavailable as error:
                        self._json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": str(error)})
                        return
                    except ReviewCopilotError as error:
                        self._json(HTTPStatus.BAD_GATEWAY, {"error": str(error)})
                        return
                    audit_response = {
                        "mode": result["mode"],
                        "message": result.get("message"),
                        "question": result.get("question"),
                        "recommendation": result.get("recommendation"),
                    }
                    interpretation_id = store.record_review_copilot_interpretation(
                        proposal_id=proposal_id,
                        operator_text=str(result["operator_text"]),
                        conversation=list(result["conversation"]),
                        response_mode=str(result["mode"]),
                        response=audit_response,
                        provider=str(result["provider"]),
                        model=str(result["model"]),
                        usage=dict(result.get("usage") or {}),
                    )
                    self._json(
                        HTTPStatus.OK,
                        {
                            "success": True,
                            **audit_response,
                            "interpretation_id": interpretation_id,
                            "provider": result["provider"],
                            "model": result["model"],
                        },
                    )
                    return
                if parsed.path == "/api/policy/action":
                    self._policy_action(payload, actor=actor)
                    return
                if parsed.path == "/api/brain-mechanics/action":
                    result = self._brain_mechanics_action(payload, actor=actor)
                    self._json(HTTPStatus.OK, {"success": True, "result": result})
                    return
                if parsed.path == "/api/review/creation":
                    result = store.review_memory_creation(
                        str(payload.get("proposal_id") or ""),
                        str(payload.get("action") or ""),
                        edited_content=(
                            str(payload.get("content")) if payload.get("content") is not None else None
                        ),
                        reason_text=str(payload.get("reason_text") or ""),
                        actor=actor,
                        decision_scope=str(payload.get("decision_scope") or "item_only"),
                    )
                    self._json(HTTPStatus.OK, {"success": True, "result": result})
                    return
                if parsed.path == "/api/review/creation/batch":
                    batch = _apply_creation_batch(store, payload, actor=actor)
                    self._json(HTTPStatus.OK, batch)
                    return
                if parsed.path == "/api/recall-sets/preview":
                    self._json(
                        HTTPStatus.OK,
                        {"success": True, "preview": store.preview_trained_recall_set()},
                    )
                    return
                if parsed.path == "/api/recall-sets/activate":
                    result = store.start_trained_recall_set(
                        actor=actor,
                        expected_preview_id=str(payload.get("preview_id") or ""),
                    )
                    self._json(HTTPStatus.OK, {"success": True, "result": result})
                    return
                if parsed.path == "/api/recall-sets/switch":
                    target = str(payload.get("target") or "")
                    snapshot = store.recall_set_snapshot()
                    if target in {"legacy", "trained"}:
                        target_id = str(
                            (snapshot.get("sets", {}).get(target) or {}).get("recall_set_id") or ""
                        )
                    else:
                        target_id = str(payload.get("recall_set_id") or target)
                    result = store.activate_recall_set(target_id, actor=actor)
                    self._json(HTTPStatus.OK, {"success": True, "result": result})
                    return
                if parsed.path == "/api/refinery/action":
                    proposed = payload.get("proposed_records")
                    result = store.apply_refinery_action(
                        str(payload.get("action") or ""),
                        str(payload.get("memory_id") or ""),
                        proposed_records=proposed if isinstance(proposed, list) else None,
                        reason_code=str(payload.get("reason_code") or "unspecified"),
                        reason_text=str(payload.get("reason_text") or ""),
                        actor=actor,
                        decision_scope=str(payload.get("decision_scope") or "item_only"),
                    )
                    self._json(HTTPStatus.OK, {"success": True, "result": result})
                    return
                if parsed.path == "/api/refinery/undo":
                    changed = store.undo_refinery_action(
                        str(payload.get("review_id") or ""), actor=actor
                    )
                    if not changed:
                        self._json(HTTPStatus.CONFLICT, {"error": "This refinery decision cannot be reversed."})
                        return
                    self._json(HTTPStatus.OK, {"success": True})
                    return
                if parsed.path == "/api/refinery/rebuild-presentations":
                    with refinery_lock:
                        worker = refinery_job.get("thread")
                        if worker and worker.is_alive():
                            self._json(HTTPStatus.CONFLICT, {"error": "a presentation rebuild is already running"})
                            return
                        refinery_runtime.update(
                            {
                                "status": "running",
                                "phase": "starting",
                                "progress": 1,
                                "message": "Starting a bounded presentation rebuild.",
                                "started_at": utc_now(),
                                "completed_at": None,
                                "error": None,
                                "result": None,
                            }
                        )
                        worker = threading.Thread(
                            target=run_refinery_rebuild,
                            name="cortex-refinery-rebuild",
                            daemon=True,
                        )
                        refinery_job["thread"] = worker
                        worker.start()
                    self._json(HTTPStatus.ACCEPTED, refinery_rebuild_status())
                    return
                if parsed.path == "/api/review/proposal":
                    result = store.decide_review_proposal(
                        str(payload.get("proposal_id") or ""),
                        str(payload.get("action") or ""),
                        reason_code=str(payload.get("reason_code") or "unspecified"),
                        reason_text=str(payload.get("reason_text") or ""),
                        actor=actor,
                        decision_scope=str(payload.get("decision_scope") or "item_only"),
                        copilot_interpretation_id=(
                            str(payload.get("copilot_interpretation_id"))
                            if payload.get("copilot_interpretation_id")
                            else None
                        ),
                    )
                    self._json(HTTPStatus.OK, {"success": True, "result": result})
                    return
                if parsed.path == "/api/review/undo":
                    review_id = str(payload.get("review_id") or "")
                    changed = store.undo_review_decision(review_id, actor=actor)
                    if not changed:
                        # Refinery decisions live in their own reversible ledger.
                        changed = store.undo_refinery_action(review_id, actor=actor)
                    if not changed:
                        self._json(HTTPStatus.CONFLICT, {"error": "This review decision cannot be reversed."})
                        return
                    self._json(HTTPStatus.OK, {"success": True})
                    return
                if parsed.path == "/api/review/conflict":
                    if str(payload.get("decision_scope") or "item_only") == "exact_duplicates":
                        raise ValueError("exact-duplicate reach is not available for a conflict review")
                    first_id = str(payload.get("first_id") or "")
                    second_id = str(payload.get("second_id") or "")
                    resolution = str(payload.get("resolution") or "")
                    changed = store.resolve_contradiction(
                        first_id,
                        second_id,
                        resolution,
                    )
                else:
                    memory_id = str(payload.get("memory_id") or "")
                    resolution = str(payload.get("resolution") or "")
                    changed = store.review_inference_with_scope(
                        memory_id,
                        resolution,
                        decision_scope=str(payload.get("decision_scope") or "item_only"),
                    )
            except ValueError as error:
                self._json(HTTPStatus.BAD_REQUEST, {"error": str(error)})
                return
            if not changed:
                self._json(HTTPStatus.CONFLICT, {"error": "This review item is no longer active. Refresh and try again."})
                return
            reason_code = str(payload.get("reason_code") or "unspecified")
            reason_text = str(payload.get("reason_text") or "")
            decision_scope = str(payload.get("decision_scope") or "item_only")
            if parsed.path == "/api/review/conflict":
                store.record_operator_review(
                    item_type="conflict",
                    item_key=f"conflict:{':'.join(sorted((first_id, second_id)))}",
                    action=resolution,
                    reason_code=reason_code,
                    reason_text=reason_text,
                    actor=actor,
                    src_id=first_id,
                    dst_id=second_id,
                    decision_scope=decision_scope,
                )
            else:
                store.record_operator_review(
                    item_type="inference",
                    item_key=f"inference:{memory_id}",
                    action=resolution,
                    reason_code=reason_code,
                    reason_text=reason_text,
                    actor=actor,
                    src_id=memory_id,
                    effect={"memory_ids": list(changed)},
                    decision_scope=decision_scope,
                )
            self._json(
                HTTPStatus.OK,
                {
                    "success": True,
                    "result": {
                        "decision_scope": decision_scope,
                        "affected_memory_ids": (
                            list(changed)
                            if parsed.path != "/api/review/conflict"
                            else [first_id, second_id]
                        ),
                    },
                },
            )

        def _policy_action(self, payload: dict[str, object], *, actor: str) -> None:
            action = str(payload.get("action") or "").casefold()
            candidate_id = str(payload.get("candidate_id") or "")
            if action == "compile":
                result = store.compile_policy_candidates()
            elif action == "replay":
                result = store.evaluate_policy_candidate(candidate_id, actor=actor)
            elif action == "start_shadow":
                result = store.start_policy_shadow(candidate_id, actor=actor)
            elif action == "promote":
                result = store.promote_policy_candidate(
                    candidate_id,
                    activation_scope=str(payload.get("activation_scope") or "scoped"),
                    actor=actor,
                )
            elif action == "reject":
                changed = store.reject_policy_candidate(
                    candidate_id,
                    reason=str(payload.get("reason") or "operator rejected"),
                    actor=actor,
                )
                if not changed:
                    raise ValueError("this policy candidate cannot be rejected")
                result = {"changed": True, "candidate_id": candidate_id}
            elif action == "rollback":
                version_id = str(payload.get("version_id") or "")
                reason = str(payload.get("reason") or "operator requested rollback")
                changed = store.rollback_policy_version(version_id, reason=reason, actor=actor)
                if not changed:
                    raise ValueError("this policy version is not active")
                result = {"changed": True, "version_id": version_id}
            else:
                raise ValueError("unsupported policy action")
            self._json(
                HTTPStatus.OK,
                {"success": True, "result": result, "policy_training": store.policy_training_snapshot()},
            )

        def _brain_mechanics_action(
            self,
            payload: dict[str, object],
            *,
            actor: str,
        ) -> dict[str, object]:
            mechanic = str(payload.get("mechanic") or "").casefold()
            action = str(payload.get("action") or "").casefold()
            item_id = str(
                payload.get("proposal_id")
                or payload.get("decision_id")
                or ""
            )
            reason = str(payload.get("reason") or "")
            if mechanic == "consolidation":
                if action == "apply":
                    return store.apply_semantic_consolidation(item_id, actor=actor)
                if action == "undo":
                    return store.undo_semantic_consolidation(item_id)
                if action == "feedback":
                    return store.record_semantic_consolidation_feedback(
                        item_id,
                        str(payload.get("label") or ""),
                        reason=reason,
                        actor=actor,
                    )
            elif mechanic == "pruning":
                if action == "apply":
                    return store.apply_adaptive_pruning(item_id, actor=actor)
                if action == "undo":
                    return store.undo_adaptive_pruning(item_id)
            elif mechanic == "weights":
                if action == "apply":
                    return store.apply_scoring_weight_proposal(
                        item_id,
                        actor=actor,
                        note=reason,
                        confirm_large_change=bool(payload.get("confirm_large_change")),
                    )
                if action == "reject":
                    return store.reject_scoring_weight_proposal(
                        item_id,
                        actor=actor,
                        note=reason,
                    )
                if action == "rollback":
                    return store.rollback_scoring_weights(
                        item_id,
                        reason=reason or "operator requested rollback",
                        actor=actor,
                    )
                if action == "factory_reset":
                    return store.factory_reset_scoring_weights(
                        str(payload.get("task_type") or "general"),
                        actor=actor,
                        note=reason or "factory reset from dashboard",
                    )
            elif mechanic == "reconsolidation":
                if action == "apply":
                    return store.apply_adaptive_reconsolidation(
                        item_id,
                        actor=actor,
                        confirm_protected=bool(payload.get("confirm_protected")),
                    )
                if action == "undo":
                    return store.undo_adaptive_reconsolidation(item_id)
                if action == "feedback":
                    return store.record_adaptive_reconsolidation_feedback(
                        item_id,
                        str(payload.get("label") or ""),
                        reason=reason,
                    )
            elif mechanic == "schemas":
                if action == "apply":
                    return store.apply_schema_formation(item_id, actor=actor)
                if action == "undo":
                    return store.undo_schema_formation(item_id)
                if action == "feedback":
                    return store.record_schema_formation_feedback(
                        item_id,
                        str(payload.get("label") or ""),
                        reason=reason,
                    )
            raise ValueError("unsupported brain-mechanics action")

        def _start_sleep(self) -> None:
            payload = self._read_json()
            if payload is None:
                return
            if str(payload.get("mode") or "shadow").casefold() != "shadow":
                self._json(HTTPStatus.BAD_REQUEST, {"error": "dashboard Sleep sessions are shadow-only"})
                return
            with sleep_lock:
                if sleep_runtime.get("status") in {"starting", "running"}:
                    self._json(HTTPStatus.CONFLICT, {"error": "a Sleep session is already running"})
                    return
                sleep_runtime.update(
                    {
                        "status": "starting",
                        "phase": "starting",
                        "progress": 1,
                        "message": "Opening a bounded shadow review.",
                        "started_at": utc_now(),
                        "completed_at": None,
                        "run_id": None,
                        "steps": [],
                        "report": None,
                        "error": None,
                    }
                )
                worker = threading.Thread(target=run_dashboard_sleep, name="cortex-dashboard-sleep", daemon=True)
                sleep_job["thread"] = worker
                worker.start()
            self._json(HTTPStatus.ACCEPTED, sleep_status())

        def _start_benchmark(self) -> None:
            payload = self._read_json()
            if payload is None:
                return
            if str(payload.get("suite") or "standard").casefold() != "standard":
                self._json(HTTPStatus.BAD_REQUEST, {"error": "only the fixed standard benchmark is available"})
                return
            with benchmark_lock:
                worker = benchmark_job.get("thread")
                active = store.benchmark_snapshot(limit=5).get("active")
                if (worker and worker.is_alive()) or active:
                    self._json(HTTPStatus.CONFLICT, {"error": "a benchmark is already running"})
                    return
                run_id = store.begin_benchmark_run(
                    suite=DASHBOARD_BENCHMARK_SUITE,
                    suite_version=DASHBOARD_BENCHMARK_VERSION,
                    corpus_memories=max(DASHBOARD_BENCHMARK_SIZES),
                    queries=DASHBOARD_BENCHMARK_QUERIES,
                )
                worker = threading.Thread(
                    target=run_dashboard_benchmark_job,
                    args=(run_id,),
                    name="cortex-dashboard-benchmark",
                    daemon=True,
                )
                benchmark_job["thread"] = worker
                worker.start()
            self._json(HTTPStatus.ACCEPTED, store.benchmark_snapshot())

        def _start_evaluation(self) -> None:
            payload = self._read_json()
            if payload is None:
                return
            if str(payload.get("suite") or "real_history").casefold() != "real_history":
                self._json(HTTPStatus.BAD_REQUEST, {"error": "only the private real-history suite is available"})
                return
            case_rows = store.active_evaluation_cases()
            if len(case_rows) < REAL_HISTORY_MIN_CASES:
                self._json(
                    HTTPStatus.CONFLICT,
                    {"error": f"label at least {REAL_HISTORY_MIN_CASES} helpful or validated tasks first"},
                )
                return
            cases = [
                HistoryCase(
                    query=str(row["query"]),
                    relevant_memory_ids=tuple(row["relevant_memory_ids"]),
                    task_type=str(row.get("task_type") or "general"),
                )
                for row in case_rows
            ]
            with evaluation_lock:
                worker = evaluation_job.get("thread")
                active = store.evaluation_snapshot(limit=5).get("active")
                if (worker and worker.is_alive()) or active:
                    self._json(HTTPStatus.CONFLICT, {"error": "a private evaluation is already running"})
                    return
                run_id = store.begin_evaluation_run(
                    suite=REAL_HISTORY_SUITE,
                    suite_version=REAL_HISTORY_VERSION,
                    case_count=len(cases),
                )
                worker = threading.Thread(
                    target=run_private_evaluation_job,
                    args=(run_id, cases),
                    name="cortex-dashboard-private-evaluation",
                    daemon=True,
                )
                evaluation_job["thread"] = worker
                worker.start()
            self._json(HTTPStatus.ACCEPTED, store.evaluation_snapshot())

        def _outcome_feedback(self, *, undo: bool) -> None:
            if not reviews_enabled:
                self._json(HTTPStatus.FORBIDDEN, {"error": "outcome feedback is disabled on this dashboard"})
                return
            payload = self._read_json()
            if payload is None:
                return
            task_id = str(payload.get("task_id") or "")
            if not task_id:
                self._json(HTTPStatus.BAD_REQUEST, {"error": "task_id is required"})
                return
            try:
                actor = auth.username() if auth.configured else "local-operator"
                if undo:
                    changed = store.undo_task_outcome_label(task_id, actor=actor)
                    if not changed:
                        self._json(HTTPStatus.CONFLICT, {"error": "this task has no active dashboard label"})
                        return
                    result: object = {"changed": True, "task_id": task_id, "outcome": None}
                else:
                    decision_scope = str(payload.get("decision_scope") or "item_only")
                    if decision_scope == "exact_duplicates":
                        raise ValueError("exact-duplicate reach is not available for an answer review")
                    result = store.label_task_outcome(
                        task_id,
                        str(payload.get("outcome") or "").casefold(),
                        actor=actor,
                    )
                    store.record_operator_review(
                        item_type="outcome",
                        item_key=f"outcome:{task_id}",
                        action=str(payload.get("outcome") or "").casefold(),
                        reason_code=str(payload.get("reason_code") or "direct_assessment"),
                        reason_text=str(payload.get("reason_text") or ""),
                        actor=actor,
                        effect={"memory_ids": result.get("memory_ids", [])},
                        decision_scope=decision_scope,
                    )
            except ValueError as error:
                self._json(HTTPStatus.BAD_REQUEST, {"error": str(error)})
                return
            self._json(HTTPStatus.OK, {"result": result, "outcome_lab": store.outcome_lab_snapshot()})

        def _memory_feedback(self) -> None:
            if not reviews_enabled:
                self._json(
                    HTTPStatus.FORBIDDEN,
                    {"error": "memory feedback is disabled on this dashboard"},
                )
                return
            payload = self._read_json()
            if payload is None:
                return
            task_id = str(payload.get("task_id") or "")[:120]
            memory_id = store.resolve_id(str(payload.get("memory_id") or ""))
            label = str(payload.get("label") or "").casefold()
            if not task_id or not memory_id:
                self._json(
                    HTTPStatus.BAD_REQUEST,
                    {"error": "task_id and a valid memory_id are required"},
                )
                return
            if label not in {"", "clear", "helpful", "irrelevant", "wrong", "outdated"}:
                self._json(
                    HTTPStatus.BAD_REQUEST,
                    {"error": "label must be helpful, irrelevant, wrong, outdated, or clear"},
                )
                return
            traces = store.memory_traces(limit=1, task_id=task_id)
            if not traces:
                self._json(HTTPStatus.NOT_FOUND, {"error": "recall trace not found"})
                return
            selected_ids = {
                str(candidate.get("memory_id") or "")
                for candidate in traces[0].get("candidate_memories", [])
                if bool(candidate.get("selected"))
            }
            if memory_id not in selected_ids:
                self._json(
                    HTTPStatus.BAD_REQUEST,
                    {"error": "feedback is limited to memories injected for this trace"},
                )
                return
            actor = auth.username() if auth.configured else "local-operator"
            try:
                result = store.set_trace_memory_feedback(
                    task_id,
                    memory_id,
                    None if label in {"", "clear"} else label,
                    actor=actor,
                )
            except ValueError as error:
                self._json(HTTPStatus.BAD_REQUEST, {"error": str(error)})
                return
            self._json(
                HTTPStatus.OK,
                {
                    "success": True,
                    **result,
                },
            )

        def _research_action(self, path: str) -> None:
            if not reviews_enabled:
                self._json(HTTPStatus.FORBIDDEN, {"error": "research and memory changes are disabled on this dashboard"})
                return
            payload = self._read_json()
            if payload is None:
                return
            actor = auth.username() if auth.configured else "local-operator"
            try:
                if path == "/api/experiment/control":
                    action = str(payload.get("action") or "start").casefold()
                    if action not in {"start", "stop"}:
                        raise ValueError("experiment action must be start or stop")
                    result = set_recall_experiment(store, active=action == "start")
                elif path == "/api/sleep/trial/start":
                    result = start_sleep_apply_trial(store, pair_limit=int(payload.get("pair_limit") or 8))
                elif path == "/api/sleep/trial/undo":
                    result = undo_sleep_apply_trial(store, str(payload.get("trial_id") or ""))
                elif path == "/api/summary/generate":
                    result = generate_summary_candidates(store, limit=int(payload.get("limit") or 6))
                elif path == "/api/summary/review":
                    result = review_summary_candidate(
                        store,
                        str(payload.get("candidate_id") or ""),
                        action=str(payload.get("action") or "").casefold(),
                        actor=actor,
                    )
                elif path == "/api/prospective/create":
                    result = create_prospective_item(
                        store,
                        content=str(payload.get("content") or ""),
                        due_at=str(payload.get("due_at") or "") or None,
                        actor=actor,
                    )
                else:
                    memory_id = store.resolve_id(str(payload.get("memory_id") or ""))
                    if not memory_id:
                        raise ValueError("prospective memory not found")
                    result = update_prospective_item(
                        store,
                        memory_id,
                        status=str(payload.get("status") or "open").casefold(),
                        due_at=(str(payload.get("due_at")) if "due_at" in payload else None),
                    )
            except (TypeError, ValueError) as error:
                self._json(HTTPStatus.BAD_REQUEST, {"error": str(error)})
                return
            self._json(HTTPStatus.OK, {"result": result})

        def _login(self) -> None:
            if not auth.configured:
                self._json(HTTPStatus.BAD_REQUEST, {"error": "authentication is disabled"})
                return
            if not self._throttle_admit():
                self._json(HTTPStatus.TOO_MANY_REQUESTS, {"error": "Too many attempts. Try again shortly."})
                return
            payload = self._read_json()
            if payload is None:
                return
            username = str(payload.get("username") or "")
            password = str(payload.get("password") or "")
            if len(username) > 128 or len(password) > 256 or not auth.verify_password(username, password):
                self._json(HTTPStatus.UNAUTHORIZED, {"error": "Username or password is incorrect."})
                return
            self._throttle_clear()
            self._json(
                HTTPStatus.OK,
                {
                    "authenticated": True,
                    "must_change_password": auth.must_change_password(),
                    "username": auth.username(),
                },
                set_cookie=self._session_cookie(auth.issue_session()),
            )

        def _change_password(self) -> None:
            payload = self._read_json()
            if payload is None:
                return
            try:
                token = auth.change_password(
                    auth.username(),
                    str(payload.get("current_password") or ""),
                    str(payload.get("new_password") or ""),
                )
            except ValueError as error:
                self._json(HTTPStatus.BAD_REQUEST, {"error": str(error)})
                return
            self._json(
                HTTPStatus.OK,
                {"success": True, "must_change_password": False, "username": auth.username()},
                set_cookie=self._session_cookie(token),
            )

        def _authorized(self, *, complete: bool) -> bool:
            # Live check, not a startup snapshot: credentials created after the
            # server started (first-run CLI reset, legacy env migration) take
            # effect immediately.
            if not auth.configured:
                return True
            authenticated = auth.session_from_cookie(self.headers.get("Cookie")) is not None
            if not authenticated:
                credentials = _basic_credentials(self.headers.get("Authorization"))
                # Throttle Basic-auth verification: each attempt runs an expensive
                # PBKDF2, so an un-limited stream of them is a CPU-exhaustion vector.
                if credentials and self._throttle_admit():
                    if auth.verify_password(*credentials):
                        authenticated = True
                        self._throttle_clear()
            return authenticated and (not complete or not auth.must_change_password())

        def _require_auth(self, *, complete: bool) -> bool:
            if self._authorized(complete=complete):
                return True
            authenticated = self._authorized(complete=False)
            if authenticated and complete:
                self._json(HTTPStatus.FORBIDDEN, {"error": "password change required", "must_change_password": True})
            else:
                self._json(HTTPStatus.UNAUTHORIZED, {"error": "authentication required"})
            return False

        def _read_json(self) -> dict[str, object] | None:
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 16_384:
                    raise ValueError
                payload = json.loads(self.rfile.read(length))
                if not isinstance(payload, dict):
                    raise ValueError
                return payload
            except (ValueError, json.JSONDecodeError, RecursionError):
                self._json(HTTPStatus.BAD_REQUEST, {"error": "invalid JSON request"})
                return None

        def _client_key(self) -> str:
            peer = self.client_address[0]
            # Only honor proxy-forwarded client IPs from a configured trusted
            # proxy; otherwise the header is spoofable and defeats throttling.
            if peer in trusted_proxies:
                forwarded = self.headers.get("CF-Connecting-IP") or self.headers.get("X-Forwarded-For") or ""
                client = forwarded.split(",", 1)[0].strip()
                if client:
                    return client
            return peer

        def _throttle_admit(self) -> bool:
            """Atomically reserve a login-attempt slot.

            The old check-then-record pair let a burst of threads all pass the
            limit check and then run PBKDF2, admitting more attempts than the
            limit. Reserving at check time closes that race: a failed try keeps
            its reservation, and a successful login releases it via
            _throttle_clear.
            """

            client = self._client_key()
            now = time.monotonic()
            with failed_logins_lock:
                recent = [stamp for stamp in failed_logins.get(client, []) if now - stamp < 300]
                if len(recent) >= 8:
                    failed_logins[client] = recent
                    return False
                recent.append(now)
                failed_logins[client] = recent
                return True

        def _throttle_clear(self) -> None:
            with failed_logins_lock:
                failed_logins.pop(self._client_key(), None)

        def _session_cookie(self, token: str) -> str:
            secure = self.headers.get("X-Forwarded-Proto", "").casefold() == "https"
            attributes = [f"{SESSION_COOKIE}={token}", "Path=/", "HttpOnly", "SameSite=Strict", "Max-Age=43200"]
            if secure:
                attributes.append("Secure")
            return "; ".join(attributes)

        @staticmethod
        def _expired_cookie() -> str:
            return f"{SESSION_COOKIE}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0"

        def _encode_body(self, payload: bytes) -> tuple[bytes, str | None]:
            accept = (self.headers.get("Accept-Encoding") or "").casefold()
            if "gzip" in accept and len(payload) >= 256:
                return gzip.compress(payload, compresslevel=6), "gzip"
            return payload, None

        def _serve_html(self, *, write_body: bool) -> None:
            body, encoding = self._encode_body(html)
            self._headers_only(
                HTTPStatus.OK,
                "text/html; charset=utf-8",
                len(body),
                content_encoding=encoding,
            )
            if write_body:
                self.wfile.write(body)

        def _serve_asset(self, spec: tuple[str, Path | None], *, write_body: bool) -> None:
            content_type, path = spec
            if path is None or not path.is_file():
                payload = b"not found"
                self._headers_only(HTTPStatus.NOT_FOUND, "text/plain; charset=utf-8", len(payload))
                if write_body:
                    self.wfile.write(payload)
                return
            payload = path.read_bytes()
            stat = path.stat()
            body, encoding = self._encode_body(payload)
            self._headers_only(
                HTTPStatus.OK,
                content_type,
                len(body),
                cache_control=_STATIC_CACHE,
                etag=f'"{stat.st_mtime_ns}-{stat.st_size}"',
                content_encoding=encoding,
            )
            if write_body:
                self.wfile.write(body)

        def _json(self, status: HTTPStatus, payload: object, *, set_cookie: str | None = None) -> None:
            self._send(
                status,
                "application/json; charset=utf-8",
                json.dumps(payload, default=str).encode(),
                set_cookie=set_cookie,
            )

        def _send(
            self,
            status: HTTPStatus,
            content_type: str,
            payload: bytes,
            *,
            set_cookie: str | None = None,
        ) -> None:
            self._headers_only(status, content_type, len(payload), set_cookie=set_cookie)
            self.wfile.write(payload)

        def _headers_only(
            self,
            status: HTTPStatus,
            content_type: str,
            content_length: int,
            *,
            set_cookie: str | None = None,
            cache_control: str = "no-store",
            etag: str | None = None,
            content_encoding: str | None = None,
        ) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(content_length))
            if set_cookie:
                self.send_header("Set-Cookie", set_cookie)
            self.send_header("Cache-Control", cache_control)
            if etag:
                self.send_header("ETag", etag)
            if content_encoding:
                self.send_header("Content-Encoding", content_encoding)
                self.send_header("Vary", "Accept-Encoding")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
                "img-src 'self' data:; worker-src 'self' blob:; form-action 'self'; "
                "base-uri 'none'; frame-ancestors 'none'",
            )
            self.end_headers()

        def log_message(self, format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{server.server_port}"
    print(f"Cortex Brain dashboard: {url}")
    print("Bound to localhost; review changes require an authenticated session. Press Ctrl-C to stop.")
    print(f"Browser authentication: {'form + signed session' if auth.configured else 'disabled'}")
    print(f"Guided review changes: {'enabled' if reviews_enabled else 'disabled (read-only)'}")
    if open_browser:
        threading.Timer(0.25, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        worker = sleep_job.get("thread")
        if worker and worker.is_alive():
            worker.join()
        benchmark_worker = benchmark_job.get("thread")
        if benchmark_worker and benchmark_worker.is_alive():
            benchmark_worker.join()
        evaluation_worker = evaluation_job.get("thread")
        if evaluation_worker and evaluation_worker.is_alive():
            evaluation_worker.join()
        refinery_worker = refinery_job.get("thread")
        if refinery_worker and refinery_worker.is_alive():
            refinery_worker.join()
        store.close()
