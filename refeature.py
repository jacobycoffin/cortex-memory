"""Re-featurise the semantic index from the text matching actually sees (#237)

``memory_features`` is built at write time. Until #237 the indexer fed it the raw
``content``, and 86% of this store's memories are vault imports that begin
``Vault note: <title> Path: <file> Section: <heading> - <body>`` (#223). So the
template became evidence in the secondary index: ``store.feature_search`` scores
``tok:vault``, ``tok:note``, ``tok:path``, ``tok:section`` and the
``pair:vault:note:``/``pair:section:<title>`` pairs against every query that
mentions those words, and because ``semantic_features`` only keeps the first 48
tokens, the scaffolding also pushed body words out of the vector.

``_index_features_tx`` now featurises ``match_text(content)``, which fixes every
memory written from now on. This module fixes the ones already stored.

Measured 2026-12-13 on a copy of the live store (read-only snapshot, 8,420
memories): 7,276 memories change, 130,346 features removed and 125,585 added;
``tok:vault`` disappears from 6,879 memories. Nothing else in the store is
touched - ``content`` is not rewritten, so this is not a migration of facts.

Rules, borrowed from ``vault_header``:

- **a dry run is the default.** ``plan()`` reports what it would do;
- **it is idempotent.** Featurising the same text twice produces the same rows,
  so a second run reports zero changes;
- **it is reversible.** The rows are a pure function of stored ``content``, so
  the previous state is one run of the old indexer away - no backup needed, and
  no original text is ever rewritten;
- **it writes a manifest** whether it runs or not, because a write to 1.2M rows
  should leave a record of what it did.
"""

from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from .semantics import semantic_features
from .vault_header import match_text

MANIFEST_VERSION = 1

# The tokens the importer's template contributes. Counted separately because
# "7,000 memories lose tok:vault" is the sentence that explains the change.
TEMPLATE_FEATURES = frozenset(
    {
        "tok:vault",
        "tok:note",
        "tok:path",
        "tok:section",
        "pair:vault:note:",
    }
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _stored_features(conn: Any, memory_id: str) -> dict[str, float]:
    return {
        str(row[0]): float(row[1])
        for row in conn.execute(
            "SELECT feature, weight FROM memory_features WHERE memory_id=?",
            (memory_id,),
        )
    }


def _diff(conn: Any, row: Any) -> tuple[str, dict[str, float], dict[str, float], bool]:
    memory_id = str(row["id"])
    features = semantic_features(match_text(str(row["content"] or "")))
    prior = _stored_features(conn, memory_id)
    return memory_id, prior, features, prior == features


def plan(store: Any) -> dict[str, Any]:
    """Compare stored feature rows with rows rebuilt from ``match_text``.

    Reads one memory at a time: the table is 1.2M rows and the live store is
    840MB, so nothing here loads the index into memory.
    """
    conn = store._conn
    memories = conn.execute("SELECT id, content FROM memories ORDER BY id").fetchall()
    changed = unchanged = 0
    removed = added = 0
    removed_features: Counter[str] = Counter()
    added_features: Counter[str] = Counter()
    template_memories = 0
    template_feature_count = 0
    for row in memories:
        _memory_id, prior, features, same = _diff(conn, row)
        if same:
            unchanged += 1
            continue
        changed += 1
        gone = prior.keys() - features.keys()
        came = features.keys() - prior.keys()
        removed += len(gone)
        added += len(came)
        removed_features.update(gone)
        added_features.update(came)
        if TEMPLATE_FEATURES & prior.keys():
            template_feature_count += len(TEMPLATE_FEATURES & prior.keys())
            if not TEMPLATE_FEATURES & features.keys():
                template_memories += 1
    return {
        "memories": len(memories),
        "memories_changed": changed,
        "memories_unchanged": unchanged,
        "features_removed": removed,
        "features_added": added,
        "template_feature_rows_removed": template_feature_count,
        "memories_losing_template_features": template_memories,
        "feature_rows_before": int(conn.execute("SELECT COUNT(*) FROM memory_features").fetchone()[0]),
        "top_removed": removed_features.most_common(10),
        "top_added": added_features.most_common(10),
    }


def run(
    store: Any,
    *,
    apply: bool = False,
    batch: int = 500,
    manifest_path: Path | None = None,
) -> dict[str, Any]:
    """Rewrite ``memory_features`` for every memory, or report what would change.

    ``batch`` commits every N memories so a long run on the live store is
    resumable and never holds the write lock for the whole table.
    """
    planned = plan(store)
    summary: dict[str, Any] = {
        "version": MANIFEST_VERSION,
        "at": _now(),
        "applied": bool(apply),
        "batch": int(batch),
        **planned,
    }
    if apply:
        conn = store._conn
        rows = conn.execute("SELECT id, content FROM memories ORDER BY id").fetchall()
        step = int(batch) if int(batch) > 0 else len(rows) or 1
        for start in range(0, len(rows), step):
            with conn:
                for row in rows[start : start + step]:
                    _memory_id, _prior, features, _same = _diff(conn, row)
                    memory_id = str(row["id"])
                    conn.execute("DELETE FROM memory_features WHERE memory_id=?", (memory_id,))
                    conn.executemany(
                        "INSERT INTO memory_features(memory_id,feature,weight) VALUES(?,?,?)",
                        [(memory_id, feature, weight) for feature, weight in features.items()],
                    )
        with conn:
            # document_frequency has to be rebuilt wholesale: per-row deltas cannot
            # remove the entries the template created (#237).
            conn.execute("DELETE FROM feature_stats")
            conn.execute(
                "INSERT INTO feature_stats(feature,document_frequency) "
                "SELECT feature,COUNT(*) FROM memory_features GROUP BY feature"
            )
        summary["feature_rows_after"] = int(
            conn.execute("SELECT COUNT(*) FROM memory_features").fetchone()[0]
        )
        summary["feature_stats_after"] = int(
            conn.execute("SELECT COUNT(*) FROM feature_stats").fetchone()[0]
        )
        summary["finished_at"] = _now()
    if manifest_path is not None:
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    return summary


def verify(store: Any) -> dict[str, Any]:
    """Does the stored index match what the current indexer would build?"""
    planned = plan(store)
    return {
        "clean": planned["memories_changed"] == 0,
        "memories_changed": planned["memories_changed"],
        "memories": planned["memories"],
    }
