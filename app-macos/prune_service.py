"""Preview and apply cascade prunes against a sandbox copy of the snapshot.

The app's brain snapshot is opened read-only.  The prune engine is only ever
pointed at ``sandbox/cortex.db``, a SQLite backup of that snapshot made once.
Opening the sandbox with ``CortexStore`` runs the normal migrations there, not
on the snapshot.  A prune that cannot prove itself is reported as unverified.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
import uuid
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

MAX_PREVIEWS = 32
PREVIEW_TTL_SECONDS = 15 * 60


class PruneUnavailable(RuntimeError):
    """The sandbox or the prune engine is not ready."""


class PruneNotFound(LookupError):
    """The requested preview or run does not exist."""


_SOURCE_DB = Path("cortex.db")
_SANDBOX_DB = Path("sandbox/cortex.db")
_LOCK = threading.RLock()
_STORE = None
_STORE_PATH: Path | None = None
_PREVIEWS: "OrderedDict[str, dict[str, Any]]" = OrderedDict()
_WARM = threading.Event()
_WARM_ERROR: str | None = None
_WARMING = False
_ENGINE_ERROR: str | None = None


def configure(source_db: str | Path, sandbox_db: str | Path) -> None:
    global _SOURCE_DB, _SANDBOX_DB, _STORE, _STORE_PATH, _WARM_ERROR, _ENGINE_ERROR
    source = Path(source_db).expanduser()
    sandbox = Path(sandbox_db).expanduser()
    with _LOCK:
        if _STORE is not None and (
            sandbox != _STORE_PATH or not sandbox.is_file()
        ):
            try:
                _STORE.close()
            except Exception:  # noqa: BLE001
                pass
            _STORE = None
            _STORE_PATH = None
        _SOURCE_DB = source
        _SANDBOX_DB = sandbox
        _WARM_ERROR = None
        _ENGINE_ERROR = None
        if not sandbox.is_file():
            _WARM.clear()


def _engine():
    global _ENGINE_ERROR
    if _ENGINE_ERROR:
        raise PruneUnavailable(_ENGINE_ERROR)
    try:
        from cortex.cascade_prune import apply as cascade_apply  # noqa: F401
        from cortex.cascade_prune import preview as cascade_preview  # noqa: F401
        from cortex.cascade_prune import verify as cascade_verify  # noqa: F401
        from cortex.store import CortexStore  # noqa: F401
    except Exception as exc:  # noqa: BLE001 - surface a useful reason, never a traceback
        _ENGINE_ERROR = (
            f"prune engine unavailable: {type(exc).__name__}: {exc}. "
            "Install the Cortex package into the app venv."
        )
        raise PruneUnavailable(_ENGINE_ERROR) from exc
    return True


def _backup_snapshot() -> None:
    global _WARM_ERROR
    if not _SOURCE_DB.is_file():
        _WARM_ERROR = f"no snapshot at {_SOURCE_DB}"
        raise PruneUnavailable(_WARM_ERROR)
    _SANDBOX_DB.parent.mkdir(parents=True, exist_ok=True)
    tmp = _SANDBOX_DB.with_name(f".{_SANDBOX_DB.name}.{os.getpid()}.tmp")
    try:
        stdlib = sqlite3.connect(f"file:{_SOURCE_DB}?mode=ro", uri=True, timeout=30)
        try:
            stdlib.execute("PRAGMA busy_timeout=30000")
            dest = sqlite3.connect(str(tmp), timeout=30)
            try:
                stdlib.backup(dest, pages=4096, sleep=0.001)
                dest.execute("PRAGMA integrity_check").fetchone()
            finally:
                dest.close()
        finally:
            stdlib.close()
        # A stale WAL beside a replaced sandbox would replay old prune decisions.
        # Remove the sidecars before publishing the new copy.
        for suffix in ("-wal", "-shm"):
            try:
                Path(str(_SANDBOX_DB) + suffix).unlink()
            except OSError:
                pass
        os.replace(tmp, _SANDBOX_DB)
    except Exception as exc:  # noqa: BLE001
        _WARM_ERROR = f"sandbox copy failed: {type(exc).__name__}: {exc}"
        try:
            tmp.unlink()
        except OSError:
            pass
        raise PruneUnavailable(_WARM_ERROR) from exc


def ensure_sandbox(*, block: bool = True) -> bool:
    """Create the sandbox if needed. Returns True when it exists."""
    global _WARMING
    _engine()
    if _SANDBOX_DB.is_file():
        _WARM.set()
        return True
    if not block:
        start_warmup()
        return False
    with _LOCK:
        if _SANDBOX_DB.is_file():
            _WARM.set()
            return True
        _WARMING = True
        try:
            _backup_snapshot()
            _WARM.set()
        finally:
            _WARMING = False
    return True


def start_warmup() -> None:
    global _WARMING
    with _LOCK:
        if _SANDBOX_DB.is_file():
            _WARM.set()
            return
        if _WARMING:
            return
        _WARMING = True
    def work() -> None:
        global _WARMING
        try:
            ensure_sandbox(block=True)
            _store()  # migrations/warm are real work; do them before first preview
        except Exception:  # noqa: BLE001 - status() carries the reason
            pass
        finally:
            _WARMING = False
    threading.Thread(target=work, name="cortex-prune-warmup", daemon=True).start()


def warmup_async() -> None:
    start_warmup()


def _store():
    global _STORE, _STORE_PATH
    _engine()
    ensure_sandbox()
    with _LOCK:
        if _STORE is None or _STORE_PATH != _SANDBOX_DB:
            from cortex.store import CortexStore

            _STORE = CortexStore(_SANDBOX_DB)
            _STORE_PATH = _SANDBOX_DB
        return _STORE


def _counts(path: Path) -> dict[str, int]:
    if not path.is_file():
        return {"memories": 0, "active": 0, "cold": 0, "archived": 0, "edges": 0}
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
    try:
        row = con.execute(
            "SELECT COUNT(*) n, SUM(state='active') a, SUM(state='cold') c,"
            " SUM(state='archived') r FROM memories"
        ).fetchone()
        edges = con.execute("SELECT COUNT(*) FROM edges").fetchone()[0]
        return {
            "memories": int(row[0] or 0),
            "active": int(row[1] or 0),
            "cold": int(row[2] or 0),
            "archived": int(row[3] or 0),
            "edges": int(edges or 0),
        }
    finally:
        con.close()


def _safe_reason(item: dict[str, Any]) -> str:
    reasons = [str(value) for value in item.get("reasons") or []]
    labels = {
        "graph_hop_1": "1 hop",
        "graph_hop_2": "2 hops",
        "rare_token_overlap": "shared rare terms",
    }
    return " · ".join(labels.get(value, value.replace("_", " ")) for value in reasons)


def _adapt_preview(plan: dict[str, Any]) -> dict[str, Any]:
    target = plan.get("target") or {}
    target_payload = {
        "id": str(target.get("id") or ""),
        "text": str(target.get("text") or ""),
        "before": str(target.get("text") or ""),
        "after": str(target.get("text") or ""),
        "state_before": str(target.get("state") or ""),
        "state_after": "archived",
        "action": "archive",
        "reason": "cascade target",
        "edge_count": int(target.get("edge_count") or 0),
    }
    candidates: list[dict[str, Any]] = []
    association_only = 0
    archive_count = 1
    redact_count = 0
    for item in plan.get("cascade_candidates") or []:
        action = str(item.get("action") or "")
        if action == "supersede":
            mapped = "redact"
            redact_count += 1
        elif action == "archive_candidate":
            mapped = "archive"
            archive_count += 1
        else:
            association_only += 1
            continue
        candidates.append({
            "id": str(item.get("memory_id") or ""),
            "before": str(item.get("before") or ""),
            "after": str(item.get("after") or ""),
            "action": mapped,
            "state_before": str(item.get("state") or ""),
            "state_after": "archived",
            "reason": _safe_reason(item),
            "hop": item.get("hop"),
            "shared_rare_tokens": item.get("shared_rare_tokens") or [],
            "removed": item.get("removed") or [],
        })
    return {
        "target": target_payload,
        "candidates": candidates,
        "association_only": association_only,
        "counts": {"archive": archive_count, "redact": redact_count},
    }


def preview(memory_id: str) -> dict[str, Any]:
    memory_id = str(memory_id or "").strip()
    if not memory_id:
        raise ValueError("memory id is required")
    from cortex.cascade_prune import preview as cascade_preview

    with _LOCK:
        store = _store()
        try:
            plan = cascade_preview(store, memory_id, limit=0)
        except ValueError as exc:
            raise PruneNotFound(str(exc)) from exc
        adapted = _adapt_preview(plan)
        run_id = str(uuid.uuid4())
        created = time.time()
        _PREVIEWS[run_id] = {
            "target_id": adapted["target"]["id"],
            "candidate_ids": [item["id"] for item in adapted["candidates"]],
            "created": created,
        }
        while len(_PREVIEWS) > MAX_PREVIEWS:
            _PREVIEWS.popitem(last=False)
        payload = {
            "run_id": run_id,
            "mode": "sandbox",
            "available": True,
            "policy_version": plan.get("policy_version") or "cascade_prune_v1",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            **adapted,
            "note": "sandbox preview · live snapshot unchanged",
        }
        return payload


def _verification_payload(result: dict[str, Any], run_id: str) -> dict[str, Any]:
    verification = dict(result.get("verification") or {})
    checks = list(verification.get("checks") or [])
    failed = sum(1 for check in checks if not check.get("ok"))
    decisions = list(result.get("decisions") or [])
    applied = sum(
        1 for decision in decisions
        if decision.get("decision") in {"superseded", "archived_empty"}
    )
    if result.get("already_applied"):
        run = result.get("run") or {}
        applied = int(run.get("applied_count") or applied or 0)
    verified = bool(verification.get("verified"))
    verification["applied"] = applied
    verification["failed"] = failed
    verification["receipt_id"] = run_id
    verification["summary"] = (
        f"{len(checks) - failed}/{len(checks)} checks passed · "
        f"target archived · {applied} redaction{'s' if applied != 1 else ''}"
        if checks
        else "server returned no verification checks"
    )
    verification["verified"] = verified
    return verification


def apply(run_id: str, candidate_ids: list[str]) -> dict[str, Any]:
    run_id = str(run_id or "").strip()
    if not run_id:
        raise ValueError("run_id is required")
    if not isinstance(candidate_ids, list) or not all(
        isinstance(value, str) for value in candidate_ids
    ):
        raise ValueError("candidate_ids must be a list of memory ids")
    with _LOCK:
        record = _PREVIEWS.get(run_id)
        if record is None:
            raise PruneNotFound("unknown or expired preview; reopen prune preview")
        if time.time() - float(record["created"]) > PREVIEW_TTL_SECONDS:
            _PREVIEWS.pop(run_id, None)
            raise PruneNotFound("preview expired; reopen prune preview")
        unknown = sorted(set(candidate_ids) - set(record["candidate_ids"]))
        if unknown:
            raise ValueError(f"candidate ids are not part of this preview: {unknown}")
        target_id = str(record["target_id"])
        live_before = _counts(_SOURCE_DB)
        from cortex.cascade_prune import apply as cascade_apply

        store = _store()
        try:
            result = cascade_apply(
                store,
                target_id,
                approved=list(candidate_ids),
                actor="cortex-app",
                run_id=run_id,
            )
        finally:
            _PREVIEWS.pop(run_id, None)
        live_after = _counts(_SOURCE_DB)
        verification = _verification_payload(result, run_id)
        return {
            "ok": True,
            "mode": "sandbox",
            "run_id": run_id,
            "already_applied": bool(result.get("already_applied")),
            "status": "applied" if verification.get("verified") else "apply_unverified",
            "verification": verification,
            "live_counts": {"before": live_before, "after": live_after},
            "sandbox_counts": _counts(_SANDBOX_DB),
            "note": "applied to sandbox · live snapshot unchanged",
        }


def verify(run_id: str) -> dict[str, Any]:
    run_id = str(run_id or "").strip()
    if not run_id:
        raise ValueError("run_id is required")
    from cortex.cascade_prune import verify as cascade_verify

    with _LOCK:
        store = _store()
        try:
            result = cascade_verify(store, run_id)
        except ValueError as exc:
            raise PruneNotFound(str(exc)) from exc
    return {
        "ok": True,
        "run_id": run_id,
        "verification": _verification_payload({"verification": result}, run_id),
        "sandbox_counts": _counts(_SANDBOX_DB),
    }


def health() -> dict[str, Any]:
    return {
        "ready": _SANDBOX_DB.is_file(),
        "warming": _WARMING,
        "error": _WARM_ERROR or _ENGINE_ERROR,
    }


def status() -> dict[str, Any]:
    counts = _counts(_SANDBOX_DB)
    return {
        "ready": _SANDBOX_DB.is_file(),
        "warming": _WARMING,
        "error": _WARM_ERROR or _ENGINE_ERROR,
        "path": str(_SANDBOX_DB),
        "bytes": _SANDBOX_DB.stat().st_size if _SANDBOX_DB.is_file() else 0,
        "counts": counts,
        "source_counts": _counts(_SOURCE_DB),
        "previews": len(_PREVIEWS),
        "policy": "cascade_prune_v1",
    }
