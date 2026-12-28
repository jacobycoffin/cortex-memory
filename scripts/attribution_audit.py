#!/usr/bin/env python3
"""Attribution audit — is L1's `used` sensor losing credits?

L1's gate is `active_used_30d_share`: active memories carrying a `used` access_log
event in the last 30 days, over all active memories. In `hermes_provider.py` a
`used` event is written only when the model cites an M: receipt or when
`attribution.score(memory, answer) >= attribution_threshold` (0.18), so a memory
that shaped an answer without echoing its own words is invisible to the gate.

Before anyone loosens that threshold to move the number, measure how much credit it
actually loses. This script takes the retrievals that got no credit, pins each one to
the turn it was injected into (`episodes.session_id + episodes.user_content =
access_log.query`), emits a deterministic sample for review, and turns the review
into (a) the sensor's false-negative rate with a one-sided 95% upper bound and
(b) what the store-side gate would read if those misses were credited.

READ-ONLY: opens the database with mode=ro and never writes to it.

    python3 scripts/attribution_audit.py --db /path/cortex.db --out /tmp/sheet.json
    python3 scripts/attribution_audit.py --db /path/cortex.db --verdicts verdicts.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sqlite3
import sys
from pathlib import Path
from typing import Any

# Retrievals of active memories that earned no `used` event in the same window.
UNCREDITED_SQL = """
WITH uncredited AS (
    SELECT a.id AS rid, a.memory_id, a.session_id, a.query, a.created_at
    FROM access_log a
    JOIN memories m ON m.id = a.memory_id
    WHERE a.event = 'retrieved'
      AND a.session_id IS NOT NULL
      AND a.query IS NOT NULL
      AND julianday(a.created_at) >= julianday('now', ?)
      AND m.state = 'active'
      AND a.memory_id NOT IN (
            SELECT memory_id FROM access_log
            WHERE event = 'used' AND julianday(created_at) >= julianday('now', ?)
      )
)
SELECT u.rid, u.memory_id, u.created_at, m.content, e.id AS episode_id,
       e.assistant_content
FROM uncredited u
JOIN memories m ON m.id = u.memory_id
LEFT JOIN episodes e ON e.id = (
    SELECT id FROM episodes
    WHERE session_id = u.session_id AND user_content = u.query
    ORDER BY id LIMIT 1
)
ORDER BY u.rid
"""


def connect(db_path: str) -> sqlite3.Connection:
    if not os.path.exists(db_path):
        sys.exit(f"database not found: {db_path}")
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def days_clause(days: int) -> str:
    return f"-{int(days)} day"


def rows_to_dicts(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    return [dict(row) for row in rows]


def coverage(con: sqlite3.Connection, days: int = 30) -> dict[str, int]:
    """How many uncredited retrievals exist, and how many can be pinned to a turn."""
    rows = rows_to_dicts(con.execute(UNCREDITED_SQL, (days_clause(days), days_clause(days))).fetchall())
    judgeable = [r for r in rows if r["episode_id"] is not None]
    return {
        "uncredited_retrievals": len(rows),
        "judgeable": len(judgeable),
        "distinct_memories": len({r["memory_id"] for r in rows}),
    }


def stable_key(rid: int) -> str:
    """Seeded, content-independent ordering so a sample is reproducible."""
    return hashlib.sha1(f"attribution-audit:{rid}".encode()).hexdigest()


def select_sample(rows: list[dict[str, Any]], n: int) -> list[dict[str, Any]]:
    judgeable = [r for r in rows if r["episode_id"] is not None]
    return sorted(judgeable, key=lambda r: stable_key(int(r["rid"])))[:n]


def clip(text: str | None, limit: int) -> str:
    flat = " ".join(str(text or "").split())
    return flat if len(flat) <= limit else flat[: limit - 1] + "…"


def build_sheet(rows: list[dict[str, Any]], chars: int = 700) -> list[dict[str, Any]]:
    return [
        {
            "rid": int(r["rid"]),
            "memory_id": r["memory_id"],
            "created_at": r["created_at"],
            "memory": clip(r["content"], chars),
            "answer": clip(r["assistant_content"], chars),
        }
        for r in rows
    ]


def rule_of_three(n: int) -> float:
    """One-sided 95% upper bound when zero misses are observed in n trials."""
    return 3.0 / n if n else 1.0


def wilson_upper(misses: int, n: int, z: float = 1.96) -> float:
    if not n:
        return 1.0
    p = misses / n
    centre = p + z * z / (2 * n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return min(1.0, (centre + half) / (1 + z * z / n))


def false_negative(misses: int, n: int) -> dict[str, float]:
    rate = misses / n if n else 0.0
    upper = rule_of_three(n) if misses == 0 else wilson_upper(misses, n)
    return {"misses": misses, "reviewed": n, "rate": rate, "upper_95": upper}


def project_gate(used_30d: int, active: int, extra: float) -> dict[str, float]:
    share = used_30d / active if active else 0.0
    projected = (used_30d + extra) / active if active else 0.0
    return {"active_used_30d_share": share, "projected_share": projected}


def load_verdicts(path: str, sheet: list[dict[str, Any]]) -> list[dict[str, Any]]:
    payload = json.loads(open(path).read())
    verdicts = payload["verdicts"] if isinstance(payload, dict) else payload
    known = {int(row["rid"]) for row in sheet}
    seen: set[int] = set()
    for verdict in verdicts:
        rid = int(verdict["rid"])
        if rid not in known:
            raise SystemExit(f"verdict for rid {rid} is not in this sheet")
        if rid in seen:
            raise SystemExit(f"duplicate verdict for rid {rid}")
        seen.add(rid)
        if not isinstance(verdict.get("used"), bool):
            raise SystemExit(f"verdict for rid {rid} needs a boolean 'used'")
    missing = sorted(known - seen)
    if missing:
        raise SystemExit(f"{len(missing)} sheet row(s) have no verdict, e.g. {missing[:3]}")
    return verdicts


def gate_counts(con: sqlite3.Connection) -> tuple[int, int]:
    active = con.execute("SELECT count(*) FROM memories WHERE state = 'active'").fetchone()[0]
    used = con.execute(
        """SELECT count(DISTINCT a.memory_id) FROM access_log a
           JOIN memories m ON m.id = a.memory_id
           WHERE a.event = 'used' AND m.state = 'active'
             AND julianday(a.created_at) >= julianday('now', '-30 day')"""
    ).fetchone()[0]
    return int(active), int(used)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", default=os.environ.get("CORTEX_DB") or
                    str(Path.home() / ".hermes" / "cortex" / "cortex.db"))
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--sample", type=int, default=20)
    ap.add_argument("--chars", type=int, default=700)
    ap.add_argument("--out", help="write the review sheet (JSON) here")
    ap.add_argument("--verdicts", help="review sheet with verdicts, to score")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    con = connect(args.db)
    rows = rows_to_dicts(con.execute(UNCREDITED_SQL, (days_clause(args.days), days_clause(args.days))).fetchall())
    stats = {
        "days": args.days,
        "uncredited_retrievals": len(rows),
        "judgeable": sum(1 for r in rows if r["episode_id"] is not None),
        "distinct_memories": len({r["memory_id"] for r in rows}),
    }
    sheet = build_sheet(select_sample(rows, args.sample), args.chars)
    if args.out:
        with open(args.out, "w") as handle:
            json.dump({"meta": stats, "sheet": sheet}, handle, indent=1)
    result: dict[str, Any] = {"meta": stats}
    if args.verdicts:
        verdicts = load_verdicts(args.verdicts, sheet)
        misses = sum(1 for v in verdicts if v["used"])
        fn = false_negative(misses, len(verdicts))
        active, used_30d = gate_counts(con)
        extra = (stats["judgeable"] / len(verdicts)) * misses if verdicts else 0.0
        gate = project_gate(used_30d, active, extra)
        result.update({"false_negative": fn, "gate": gate,
                       "gate_threshold": 0.30,
                       "verdict": "PASS" if gate["projected_share"] >= 0.30 else "FAIL"})
        print(f"reviewed {fn['reviewed']} uncredited pairs: {misses} were actually used")
        print(f"sensor false-negative rate {fn['rate']:.1%} (95% upper bound {fn['upper_95']:.1%})")
        print(f"gate reads {gate['active_used_30d_share']:.1%} ({used_30d}/{active}); "
              f"crediting every missed use would read {gate['projected_share']:.1%} -> {result['verdict']}")
    if args.json:
        print(json.dumps(result, indent=1))
    elif not args.verdicts:
        print(f"{stats['uncredited_retrievals']} uncredited retrievals of active memories in {args.days}d; "
              f"{stats['judgeable']} pin to a turn ({stats['judgeable'] / max(1, stats['uncredited_retrievals']):.0%})")
        print(f"sample of {len(sheet)} written to {args.out or '(no --out)'}")


if __name__ == "__main__":
    main()
