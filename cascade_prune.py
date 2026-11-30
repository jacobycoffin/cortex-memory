"""Cascade-aware pruning: preview, apply, and prove it.

A cascade prune never deletes a memory.  It has three observable phases:

* :func:`preview` computes, without writing anything, the target memory, its
  direct edges, and every *cascade candidate*: a neighbour within two hops or a
  memory that shares at least two rare tokens with the target.  Each candidate
  carries a concrete ``before``/``after`` pair — the exact text that would be
  removed and the exact text that would remain.
* :func:`apply` archives the target (state ``archived``) and, for every approved
  candidate whose redaction is non-empty, writes a *new* memory row containing
  the ``after`` text and supersedes the old row (old row archived, new row
  pointing back through ``supersedes_id``).  Every step lands in
  ``prune_runs``/``prune_candidates``.
* :func:`verify` re-runs the preview query after apply and asserts the target is
  no longer recallable, no active memory still contains a removed clause, and
  the target has no live edges.  The result is returned with the apply payload;
  a prune that cannot prove itself is reported as unverified, never as success.

Rarity is deliberately strict: a token is rare when fewer than 0.5% of the
current (active + cold) memories contain it.  Small corpora therefore need a
larger test fixture rather than a looser rule.
"""

from __future__ import annotations

import json
import re
import uuid
from collections import defaultdict
from typing import Any, Iterable, Sequence

from .store import CortexStore, content_hash, utc_now

CASCADE_PRUNE_POLICY_VERSION = "cascade_prune_v1"
MAX_HOPS = 2
RARE_TOKEN_RATIO = 0.005
MIN_RARE_TOKENS = 2
DEFAULT_CANDIDATE_LIMIT = 0  # 0 means "return every candidate"
_MIN_TOKEN_LENGTH = 4

RECALLABLE_STATES = ("active", "cold")

_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9_'’\-]*")
_SENTENCE_RE = re.compile(r"[^.!?\n]+(?:[.!?]+|\n|$)")
_CLAUSE_RE = re.compile(r"[^;,]+(?:[;,]|$)")

_STOPWORDS = frozenset(
    """
    a about above after again against all also am an and any are as at be because been
    before being below between both but by can cannot could did do does doing down during
    each few for from further had has have having he her here hers herself him himself his
    how i if in into is it its itself just me more most my myself no nor not now of off on
    once only or other ought our ours ourselves out over own same she should so some such
    than that the their theirs them themselves then there these they this those through to
    too under until up very was we were what when where which while who whom why will with
    would you your yours yourself yourselves
    """.split()
)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS prune_runs (
    run_id TEXT PRIMARY KEY,
    target_id TEXT NOT NULL,
    mode TEXT NOT NULL,
    actor TEXT NOT NULL,
    policy_version TEXT NOT NULL,
    target_state_before TEXT,
    target_state_after TEXT,
    candidate_count INTEGER NOT NULL DEFAULT 0,
    approved_count INTEGER NOT NULL DEFAULT 0,
    applied_count INTEGER NOT NULL DEFAULT 0,
    candidates_json TEXT NOT NULL DEFAULT '[]',
    decisions_json TEXT NOT NULL DEFAULT '[]',
    verification_json TEXT,
    verified INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL,
    error TEXT,
    created_at TEXT NOT NULL,
    completed_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_prune_runs_target ON prune_runs(target_id, created_at DESC);
CREATE TABLE IF NOT EXISTS prune_candidates (
    run_id TEXT NOT NULL,
    candidate_id TEXT NOT NULL,
    hop INTEGER,
    shared_tokens_json TEXT NOT NULL DEFAULT '[]',
    before_text TEXT NOT NULL DEFAULT '',
    after_text TEXT NOT NULL DEFAULT '',
    removed_json TEXT NOT NULL DEFAULT '[]',
    decision TEXT NOT NULL,
    new_memory_id TEXT,
    decided_at TEXT NOT NULL,
    PRIMARY KEY (run_id, candidate_id)
);
CREATE TABLE IF NOT EXISTS prune_edge_tombstones (
    run_id TEXT NOT NULL,
    src_id TEXT NOT NULL,
    dst_id TEXT NOT NULL,
    relation TEXT NOT NULL,
    tombstoned_at TEXT NOT NULL,
    PRIMARY KEY (run_id, src_id, dst_id, relation)
);
"""


# --------------------------------------------------------------------------- helpers


def _normalize_space(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _tokens(text: str) -> list[str]:
    return [token for token in _TOKEN_RE.findall(str(text or "").casefold()) if token]


def _content_tokens(text: str) -> set[str]:
    return {
        token
        for token in _tokens(text)
        if len(token) >= _MIN_TOKEN_LENGTH and token not in _STOPWORDS and not token.isdigit()
    }


def _corpus(store: CortexStore) -> list[dict[str, Any]]:
    """Current memories, i.e. everything recall would consider."""

    with store._lock:  # noqa: SLF001 - store exposes no read-only cursor
        rows = store._conn.execute(  # noqa: SLF001
            """SELECT id, content, state FROM memories
               WHERE state IN ('active','cold') ORDER BY id"""
        ).fetchall()
    return [{"id": str(row["id"]), "content": str(row["content"]), "state": str(row["state"])} for row in rows]


def _document_frequency(corpus: Sequence[dict[str, Any]]) -> dict[str, int]:
    frequency: dict[str, int] = defaultdict(int)
    for item in corpus:
        for token in _content_tokens(item["content"]):
            frequency[token] += 1
    return dict(frequency)


def _rare_tokens(corpus: Sequence[dict[str, Any]]) -> dict[str, int]:
    total = len(corpus)
    if total == 0:
        return {}
    frequency = _document_frequency(corpus)
    return {token: count for token, count in frequency.items() if count / total < RARE_TOKEN_RATIO}


def _neighbours(store: CortexStore, memory_id: str, max_hops: int = MAX_HOPS) -> dict[str, int]:
    """Return ``{neighbour_id: hop}`` for every memory within ``max_hops`` hops."""

    seen: dict[str, int] = {}
    frontier = {memory_id}
    with store._lock:  # noqa: SLF001
        for hop in range(1, max_hops + 1):
            if not frontier:
                break
            placeholders = ",".join("?" for _ in frontier)
            params = list(frontier) + list(frontier)
            rows = store._conn.execute(  # noqa: SLF001
                f"""SELECT src_id, dst_id FROM edges
                    WHERE src_id IN ({placeholders}) OR dst_id IN ({placeholders})""",
                params,
            ).fetchall()
            next_frontier: set[str] = set()
            for row in rows:
                for other in (str(row["src_id"]), str(row["dst_id"])):
                    if other == memory_id or other in seen:
                        continue
                    next_frontier.add(other)
            for other in next_frontier:
                seen[other] = hop
            frontier = next_frontier
    return seen


def _direct_edges(store: CortexStore, memory_id: str) -> dict[str, Any]:
    with store._lock:  # noqa: SLF001
        rows = store._conn.execute(  # noqa: SLF001
            """SELECT src_id, dst_id, relation, weight, evidence_count
               FROM edges WHERE src_id=? OR dst_id=?
               ORDER BY relation, src_id, dst_id""",
            (memory_id, memory_id),
        ).fetchall()
    by_type: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        outbound = str(row["src_id"]) == memory_id
        by_type[str(row["relation"])].append(
            {
                "direction": "out" if outbound else "in",
                "other_id": str(row["dst_id"]) if outbound else str(row["src_id"]),
                "weight": round(float(row["weight"]), 4),
                "evidence_count": int(row["evidence_count"]),
            }
        )
    return {"count": len(rows), "by_type": dict(by_type)}


def _redact(content: str, tokens: set[str]) -> dict[str, Any]:
    """Compute the exact text a redaction removes and what remains.

    Matching sentences are reduced to the clauses that actually carry a matched
    token; a whole sentence is only removed when dropping the clause would leave
    a meaningless fragment.  Nothing here is described — the returned strings
    are the literal before/after values.
    """

    if not tokens:
        return {"before": content, "after": content, "removed": [], "kind": "none"}
    kept: list[str] = []
    removed: list[str] = []
    for match in _SENTENCE_RE.finditer(content):
        sentence = match.group(0).strip()
        if not sentence:
            continue
        sentence_tokens = _content_tokens(sentence)
        if not sentence_tokens & tokens:
            kept.append(sentence)
            continue
        clauses = [clause.strip() for clause in _CLAUSE_RE.findall(sentence) if clause.strip()]
        if len(clauses) > 1:
            hit = [clause for clause in clauses if _content_tokens(clause) & tokens]
            rest = [clause for clause in clauses if clause not in hit]
            rest_words = sum(len(_content_tokens(clause)) for clause in rest)
            if hit and rest and rest_words >= 4:
                removed.extend(hit)
                kept.append(" ".join(rest))
                continue
        removed.append(sentence)
    after = _normalize_space(" ".join(kept))
    if after and after[-1] not in ".!?":
        after += "."
    kind = "none" if not removed else ("sentence" if len(removed) == 1 else "clauses")
    return {
        "before": content,
        "after": after,
        "removed": removed,
        "kind": kind,
    }


def _memory_summary(store: CortexStore, memory_id: str, row: dict[str, Any] | None = None) -> dict[str, Any]:
    row = row or store.get_memory(memory_id)
    if row is None:
        raise ValueError(f"unknown memory: {memory_id}")
    strength = store.compute_strength(memory_id) or {}
    edges = _direct_edges(store, memory_id)
    return {
        "id": str(row["id"]),
        "text": str(row["content"]),
        "state": str(row["state"]),
        "strength": strength.get("strength"),
        "last_used": row.get("last_used_at") or row.get("last_retrieved_at"),
        "edge_count": edges["count"],
        "important": bool(row.get("pinned") or row.get("protected")),
    }


def _candidate_payload(
    store: CortexStore,
    item: dict[str, Any],
    *,
    hop: int | None,
    shared_rare: list[str],
    matched: list[str],
) -> dict[str, Any]:
    redaction = _redact(item["content"], set(matched))
    reasons: list[str] = []
    if hop is not None:
        reasons.append(f"graph_hop_{hop}")
    if len(shared_rare) >= MIN_RARE_TOKENS:
        reasons.append("rare_token_overlap")
    if not redaction["removed"]:
        action = "none"
    elif not redaction["after"]:
        # The whole memory is the offending text; there is nothing left to keep.
        action = "archive_candidate"
    else:
        action = "supersede"
    return {
        "memory_id": item["id"],
        "state": item["state"],
        "hop": hop,
        "reasons": reasons,
        "shared_rare_tokens": shared_rare,
        "matched_tokens": matched,
        "edge_count": _direct_edges(store, item["id"])["count"],
        "before": redaction["before"],
        "after": redaction["after"],
        "removed": redaction["removed"],
        "redaction": redaction["kind"],
        "action": action,
        "requires_new_version": action == "supersede",
    }


def preview(
    store: CortexStore,
    memory_id: str,
    *,
    max_hops: int = MAX_HOPS,
    limit: int = DEFAULT_CANDIDATE_LIMIT,
) -> dict[str, Any]:
    """Return the full prune plan for ``memory_id``.  Reads only, never writes."""

    resolved = store.resolve_id(str(memory_id)) or str(memory_id)
    row = store.get_memory(resolved)
    if row is None:
        raise ValueError(f"unknown memory: {memory_id}")

    corpus = _corpus(store)
    rare = _rare_tokens(corpus)
    target_tokens = _content_tokens(row["content"])
    target_rare = {token: count for token, count in rare.items() if token in target_tokens}
    neighbours = _neighbours(store, resolved, max_hops=max_hops)

    candidates: list[dict[str, Any]] = []
    for item in corpus:
        if item["id"] == resolved:
            continue
        tokens = _content_tokens(item["content"])
        shared = sorted(set(target_rare) & tokens)
        hop = neighbours.get(item["id"])
        token_hit = len(shared) >= MIN_RARE_TOKENS
        if not token_hit and hop is None:
            continue
        # Only distinctive (rare) shared tokens justify rewriting text.  A plain
        # graph neighbour with no distinctive overlap is an association to
        # review, not a sentence to cut.
        matched = shared if len(shared) >= MIN_RARE_TOKENS else []
        candidates.append(
            _candidate_payload(store, item, hop=hop, shared_rare=shared, matched=matched)
        )

    candidates.sort(key=lambda item: (item["hop"] is None, item["hop"] or 99, item["memory_id"]))
    total = len(candidates)
    effective = total if not limit or int(limit) <= 0 else max(1, int(limit))
    truncated = max(0, total - effective)
    payload = {
        "policy_version": CASCADE_PRUNE_POLICY_VERSION,
        "mode": "preview",
        "writes": 0,
        "target": _memory_summary(store, resolved, row),
        "edges": _direct_edges(store, resolved),
        "cascade_candidates": candidates[:effective],
        "candidate_count": total,
        "truncated": truncated,
        "rarity": {
            "max_memories_with_token": max(0, int(len(corpus) * RARE_TOKEN_RATIO - 1e-9)),
            "corpus_size": len(corpus),
            "min_shared_rare_tokens": MIN_RARE_TOKENS,
        },
    }
    return payload


# --------------------------------------------------------------------------- apply


def _install_schema(store: CortexStore) -> None:
    with store._lock:  # noqa: SLF001
        store._conn.executescript(_SCHEMA)  # noqa: SLF001
        store._conn.commit()  # noqa: SLF001


def _load_run(store: CortexStore, run_id: str) -> dict[str, Any] | None:
    with store._lock:  # noqa: SLF001
        row = store._conn.execute("SELECT * FROM prune_runs WHERE run_id=?", (run_id,)).fetchone()  # noqa: SLF001
    return dict(row) if row else None


def _supersede(store: CortexStore, candidate: dict[str, Any], run_id: str) -> str | None:
    """Write the redacted text as a new memory row and archive the old one."""

    old = store.get_memory(candidate["memory_id"])
    if old is None:
        return None
    new_id, _created = store.add_memory(
        candidate["after"],
        kind=str(old.get("kind") or "semantic"),
        source_type="cascade_prune",
        source_category=str(old.get("source_category") or "AGENT_INFERENCE"),
        origin_source_category=str(old.get("origin_source_category") or "AGENT_INFERENCE"),
        source_ref=f"cascade_prune:{run_id}",
        session_id=old.get("session_id"),
        context_mode=str(old.get("context_mode") or "standalone"),
        scope=old.get("scope") or {},
        entities=old.get("entities") or [],
        preconditions=old.get("preconditions") or {},
        source_context=old.get("source_context"),
        applicable_systems=old.get("applicable_systems") or [],
        applicable_versions=old.get("applicable_versions") or [],
        observed_at=old.get("observed_at"),
        confidence=float(old.get("confidence") or 0.65),
        currentness_confidence=float(old.get("currentness_confidence") or 0.75),
        importance=float(old.get("importance") or 0.5),
        uniqueness=float(old.get("uniqueness") or 1.0),
        volatility=float(old.get("volatility") or 0.4),
        trust=float(old.get("trust") or 0.7),
        valid_from=old.get("valid_from"),
        valid_to=old.get("valid_to"),
        subject=old.get("subject"),
        predicate=old.get("predicate"),
        object_value=old.get("object_value"),
        extraction_method=str(old.get("extraction_method") or "unknown"),
        supersedes_id=str(old["id"]),
        state="active",
    )
    store.set_state(
        str(old["id"]),
        "archived",
        reason=f"cascade prune {run_id}: superseded by {new_id}",
    )
    return new_id


def _archive_target(store: CortexStore, memory_id: str, run_id: str) -> None:
    """Archive the target and tombstone every incident edge."""

    now = utc_now()
    with store.transaction() as conn:
        edges = conn.execute(
            """SELECT src_id, dst_id, relation FROM edges
               WHERE src_id=? OR dst_id=?""",
            (memory_id, memory_id),
        ).fetchall()
        for edge in edges:
            conn.execute(
                """INSERT OR IGNORE INTO prune_edge_tombstones(
                   run_id, src_id, dst_id, relation, tombstoned_at) VALUES(?,?,?,?,?)""",
                (
                    run_id,
                    str(edge["src_id"]),
                    str(edge["dst_id"]),
                    str(edge["relation"]),
                    now,
                ),
            )
        conn.execute("DELETE FROM edges WHERE src_id=? OR dst_id=?", (memory_id, memory_id))
    store.set_state(memory_id, "archived", reason=f"cascade prune {run_id}: target archived")


def apply(
    store: CortexStore,
    memory_id: str,
    *,
    approved: Iterable[str] | None = None,
    actor: str = "unknown",
    run_id: str | None = None,
    max_hops: int = MAX_HOPS,
    limit: int = DEFAULT_CANDIDATE_LIMIT,
) -> dict[str, Any]:
    """Archive the target and supersede approved cascade candidates.

    ``approved`` defaults to every candidate whose redaction is non-empty.
    Passing an empty sequence archives the target only.  Re-applying the same
    ``run_id`` is a no-op: it returns the recorded decisions and re-runs
    verification without writing anything.
    """

    _install_schema(store)
    run_id = str(run_id or uuid.uuid4())
    prior = _load_run(store, run_id)
    if prior is not None and prior["status"] in {"applied", "apply_unverified", "failed"}:
        return {
            "policy_version": CASCADE_PRUNE_POLICY_VERSION,
            "mode": prior["mode"],
            "run_id": run_id,
            "already_applied": True,
            "writes": 0,
            "run": prior,
            "verification": verify(store, run_id),
        }

    plan = preview(store, memory_id, max_hops=max_hops, limit=limit)
    target_id = plan["target"]["id"]
    candidates = {item["memory_id"]: item for item in plan["cascade_candidates"]}
    if approved is None:
        approved_ids = [
            item["memory_id"]
            for item in plan["cascade_candidates"]
            if item["action"] in {"supersede", "archive_candidate"}
        ]
    else:
        approved_ids = [str(value) for value in approved]
        unknown = [value for value in approved_ids if value not in candidates]
        if unknown:
            raise ValueError(f"approved ids are not candidates of this preview: {sorted(unknown)}")

    now = utc_now()
    target_row = store.get_memory(target_id) or {}
    with store.transaction() as conn:
        conn.execute(
            """INSERT INTO prune_runs(
               run_id,target_id,mode,actor,policy_version,target_state_before,
               candidate_count,approved_count,candidates_json,status,created_at
               ) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (
                run_id,
                target_id,
                "apply",
                str(actor)[:200] or "unknown",
                CASCADE_PRUNE_POLICY_VERSION,
                str(target_row.get("state") or ""),
                len(plan["cascade_candidates"]),
                len(approved_ids),
                json.dumps(plan["cascade_candidates"], ensure_ascii=True, sort_keys=True),
                "running",
                now,
            ),
        )

    decisions: list[dict[str, Any]] = []
    new_ids: dict[str, str | None] = {}
    try:
        _archive_target(store, target_id, run_id)
        for item in plan["cascade_candidates"]:
            if item["memory_id"] not in approved_ids:
                decision = "skipped"
                new_id = None
            elif item["action"] == "supersede":
                new_id = _supersede(store, item, run_id)
                decision = "superseded"
            elif item["action"] == "archive_candidate":
                store.set_state(
                    item["memory_id"],
                    "archived",
                    reason=f"cascade prune {run_id}: only the removed clause remained",
                )
                new_id = None
                decision = "archived_empty"
            else:
                decision = "no_text_change"
                new_id = None
            new_ids[item["memory_id"]] = new_id
            decisions.append(
                {
                    "memory_id": item["memory_id"],
                    "decision": decision,
                    "new_memory_id": new_id,
                    "removed": item["removed"],
                }
            )
        with store.transaction() as conn:
            for item, decision in zip(plan["cascade_candidates"], decisions):
                conn.execute(
                    """INSERT INTO prune_candidates(
                       run_id,candidate_id,hop,shared_tokens_json,before_text,after_text,
                       removed_json,decision,new_memory_id,decided_at
                       ) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                    (
                        run_id,
                        item["memory_id"],
                        item["hop"],
                        json.dumps(item["shared_rare_tokens"], sort_keys=True),
                        item["before"],
                        item["after"],
                        json.dumps(item["removed"], ensure_ascii=True),
                        decision["decision"],
                        decision["new_memory_id"],
                        utc_now(),
                    ),
                )
    except Exception as exc:  # noqa: BLE001 - the run row must record the failure
        with store.transaction() as conn:
            conn.execute(
                "UPDATE prune_runs SET status='failed',error=?,completed_at=? WHERE run_id=?",
                (f"{type(exc).__name__}: {str(exc)[:500]}", utc_now(), run_id),
            )
        raise

    with store.transaction() as conn:
        state_row = conn.execute("SELECT state FROM memories WHERE id=?", (target_id,)).fetchone()
        conn.execute(
            """UPDATE prune_runs
               SET status='applying',target_state_after=?,decisions_json=?,completed_at=?
               WHERE run_id=?""",
            (
                str(state_row["state"]) if state_row else None,
                json.dumps(decisions, ensure_ascii=True, sort_keys=True),
                utc_now(),
                run_id,
            ),
        )

    verification = verify(store, run_id)
    with store.transaction() as conn:
        conn.execute(
            """UPDATE prune_runs
               SET status=?,verified=?,verification_json=?,applied_count=?,completed_at=?
               WHERE run_id=?""",
            (
                "applied" if verification["verified"] else "apply_unverified",
                1 if verification["verified"] else 0,
                json.dumps(verification, ensure_ascii=True, sort_keys=True),
                sum(1 for item in decisions if item["decision"] == "superseded"),
                utc_now(),
                run_id,
            ),
        )
    return {
        "policy_version": CASCADE_PRUNE_POLICY_VERSION,
        "mode": "apply",
        "run_id": run_id,
        "already_applied": False,
        "writes": 1 + sum(1 for item in decisions if item["decision"] == "superseded") * 2,
        "target": plan["target"],
        "candidates": plan["cascade_candidates"],
        "decisions": decisions,
        "verification": verification,
    }


# --------------------------------------------------------------------------- verify


def _active_memories_containing(store: CortexStore, clause: str, *, exclude: str) -> list[str]:
    clause = _normalize_space(clause)
    if not clause:
        return []
    with store._lock:  # noqa: SLF001
        rows = store._conn.execute(  # noqa: SLF001
            """SELECT id FROM memories
               WHERE state IN ('active','cold') AND id<>? AND instr(content, ?) > 0
               ORDER BY id""",
            (exclude, clause),
        ).fetchall()
    return [str(row["id"]) for row in rows]


def verify(store: CortexStore, run_id: str) -> dict[str, Any]:
    """Re-run the post-conditions for a completed apply run."""

    run = _load_run(store, run_id)
    if run is None:
        raise ValueError(f"unknown prune run: {run_id}")
    checks: list[dict[str, Any]] = []

    target = store.get_memory(str(run["target_id"]))
    recallable = bool(target is not None and str(target["state"]) in RECALLABLE_STATES)
    checks.append(
        {
            "name": "target_not_recallable",
            "ok": target is not None and not recallable,
            "detail": {
                "target_id": str(run["target_id"]),
                "state": str(target["state"]) if target else None,
            },
        }
    )

    with store._lock:  # noqa: SLF001
        live_edges = store._conn.execute(  # noqa: SLF001
            "SELECT COUNT(*) AS n FROM edges WHERE src_id=? OR dst_id=?",
            (run["target_id"], run["target_id"]),
        ).fetchone()["n"]
        tombstoned = store._conn.execute(  # noqa: SLF001
            "SELECT COUNT(*) AS n FROM prune_edge_tombstones WHERE run_id=?",
            (run_id,),
        ).fetchone()["n"]
    checks.append(
        {
            "name": "target_edges_tombstoned",
            "ok": int(live_edges) == 0,
            "detail": {"live_edges": int(live_edges), "tombstones": int(tombstoned)},
        }
    )

    decisions = json.loads(run.get("decisions_json") or "[]")
    stragglers: list[dict[str, str]] = []
    for decision in decisions:
        if decision.get("decision") not in {"superseded", "archived_empty"}:
            continue
        for clause in decision.get("removed") or []:
            hits = _active_memories_containing(store, str(clause), exclude=str(run["target_id"]))
            for hit in hits:
                stragglers.append({"clause": str(clause), "memory_id": hit})
    checks.append(
        {
            "name": "removed_clauses_absent_from_active_recall",
            "ok": not stragglers,
            "detail": {"checked": len(decisions), "stragglers": stragglers[:20]},
        }
    )

    verified = all(check["ok"] for check in checks)
    return {
        "run_id": run_id,
        "verified": verified,
        "checks": checks,
        "checked_at": utc_now(),
    }


def database_fingerprint(store: CortexStore) -> dict[str, Any]:
    """Logical row counts plus a content hash, for idempotency assertions.

    Hashes the durable contents rather than the file so a read-only preview can
    be proven non-mutating even while SQLite holds a WAL.
    """

    tables = ("memories", "memory_versions", "edges", "prune_runs", "prune_candidates", "prune_edge_tombstones")
    counts: dict[str, int] = {}
    digest = __import__("hashlib").sha256()
    with store._lock:  # noqa: SLF001
        for table in tables:
            exists = store._conn.execute(  # noqa: SLF001
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
            ).fetchone()
            if not exists:
                counts[table] = 0
                digest.update(f"{table}:absent\n".encode())
                continue
            rows = store._conn.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall()  # noqa: S608 - fixed names
            counts[table] = len(rows)
            for row in rows:
                digest.update(json.dumps(list(row), default=str, ensure_ascii=True).encode())
            # content hash keeps the fingerprint tied to what recall would see
        memories = store._conn.execute(  # noqa: SLF001
            "SELECT id, state, content FROM memories WHERE state IN ('active','cold') ORDER BY id"
        ).fetchall()
        for row in memories:
            digest.update(f"{row['id']}|{row['state']}|{content_hash(str(row['content']))}\n".encode())
    return {"counts": counts, "sha256": digest.hexdigest()}


__all__ = [
    "CASCADE_PRUNE_POLICY_VERSION",
    "MIN_RARE_TOKENS",
    "RARE_TOKEN_RATIO",
    "apply",
    "database_fingerprint",
    "preview",
    "verify",
]
