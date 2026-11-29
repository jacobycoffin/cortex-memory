"""Gate metrics: every number a gate names is measured by the predicate that name describes.

The programme closes levels on measured gates -- ``cold_share < 40%``, a proposal queue that is
not silently empty -- and two of those numbers were measuring something else:

- ``cold_share`` was ``active_never_used / active``: the share of *active* memories that have
  never been used, **not** the share of the store in ``state='cold'`` (which was 2.8%). Cooling a
  memory that has been used lowers ``active`` and so *raises* the old number while making the
  store colder, so the gate could never be read as written.
- ``pending_proposals`` counted ``memory_write_decisions.decision='needs_context'`` -- a queue that
  held 0 rows -- while ``sleep_proposals`` held 92 ``proposed`` rows and grew every night. The
  weekly digest therefore reported an empty review queue beside a real one.

The rule this module enforces: **a metric's name is its predicate.** Where the old name described
something else the metric is renamed; the number is never reinterpreted to fit the name, and both
readings are reported separately rather than one absorbing the other.

| metric | predicate |
|---|---|
| ``active_never_used_share`` | active memories with no ``used`` event / active memories |
| ``cold_state_share`` | memories in ``state='cold'`` / all memories |
| ``active_used_30d_share`` | active memories used in the last 30 days / active memories |
| ``pruning_regret`` | rows in ``pruning_regret`` |
| ``co_used_edges`` | rows in ``edges`` with relation='co_used' |
| ``proposals_waiting`` | ``sleep_proposals`` with ``status='proposed'`` |
| ``proposals_waiting_by_kind`` | the same rows, grouped by ``kind`` |
| ``write_context_queue`` | ``memory_write_decisions`` with ``decision='needs_context'`` |

Absence is reported as ``None``, never as ``0``: a missing table means "not measurable on this
checkout", not "the queue is empty". A zero that means "I could not look" is the same bug this
module exists to remove, one layer down.
"""

from __future__ import annotations

import sqlite3
from typing import Any

# The predicate each name promises, in one sentence. Kept next to the SQL so the two are read
# together, and asserted by tests/test_gate_metrics.py.
PREDICATES: dict[str, str] = {
    "active_never_used_share": "active memories with no used event / active memories",
    "cold_state_share": "memories in state='cold' / all memories",
    "active_used_30d_share": "active memories used in the last 30 days / active memories",
    "pruning_regret": "rows in pruning_regret",
    "co_used_edges": "rows in edges with relation='co_used'",
    "proposals_waiting": "sleep_proposals with status='proposed'",
    "proposals_waiting_by_kind": "sleep_proposals with status='proposed', grouped by kind",
    "write_context_queue": "memory_write_decisions with decision='needs_context'",
}

QUERIES: dict[str, str] = {
    "active_never_used_share": """
        select count(*) from memories m
        where m.state='active'
          and m.id not in (select memory_id from access_log where event='used')
    """,
    "cold_state_share": "select count(*) from memories where state='cold'",
    "active_used_30d_share": """
        select count(*) from memories m
        where m.state='active'
          and m.id in (select memory_id from access_log
                       where event='used' and created_at >= datetime('now','-30 day'))
    """,
    "pruning_regret": "select count(*) from pruning_regret",
    "co_used_edges": "select count(*) from edges where relation='co_used'",
    "proposals_waiting": "select count(*) from sleep_proposals where status='proposed'",
    "write_context_queue": """
        select count(*) from memory_write_decisions where decision='needs_context'
    """,
}

BY_KIND = """
    select kind, count(*) n from sleep_proposals where status='proposed'
    group by kind order by n desc, kind
"""

TOTAL = "select count(*) from memories"
ACTIVE = "select count(*) from memories where state='active'"


def _scalar(conn: sqlite3.Connection, sql: str) -> int | None:
    """None means "not measurable here", which is not the same as zero."""
    try:
        row = conn.execute(sql).fetchone()
    except sqlite3.Error:
        return None
    return int(row[0] or 0) if row is not None else None


def _share(numerator: int | None, denominator: int | None) -> float | None:
    if numerator is None or not denominator:
        return None
    return round(numerator / denominator, 3)


def cold_state_share(conn: sqlite3.Connection) -> float | None:
    """Share of the whole store that is *cold*. Not the never-used share: see module docstring."""
    return _share(_scalar(conn, QUERIES["cold_state_share"]), _scalar(conn, TOTAL))


def active_never_used_share(conn: sqlite3.Connection) -> float | None:
    """Share of *active* memories that have never been used. This is the L3 gate number."""
    return _share(_scalar(conn, QUERIES["active_never_used_share"]), _scalar(conn, ACTIVE))


def active_used_30d_share(conn: sqlite3.Connection) -> float | None:
    """Share of *active* memories used in the last 30 days. This is the L1 gate number."""
    return _share(_scalar(conn, QUERIES["active_used_30d_share"]), _scalar(conn, ACTIVE))


def proposals_waiting_by_kind(conn: sqlite3.Connection) -> dict[str, int] | None:
    """The review queue split by kind, largest first. None when the table does not exist."""
    try:
        rows = conn.execute(BY_KIND).fetchall()
    except sqlite3.Error:
        return None
    return {str(kind): int(n) for kind, n in rows}


def proposals_waiting(conn: sqlite3.Connection) -> int | None:
    """Rows a person still has to decide on. Empty table reads 0; missing table reads None."""
    return _scalar(conn, QUERIES["proposals_waiting"])


def write_context_queue(conn: sqlite3.Connection) -> int | None:
    """What ``pending_proposals`` used to count. A different queue; it keeps its own name."""
    return _scalar(conn, QUERIES["write_context_queue"])


def waiting_sentence(conn: sqlite3.Connection) -> str:
    """One line a digest can print: the real queue and its shape, or an explicit absence."""
    by_kind = proposals_waiting_by_kind(conn)
    if by_kind is None:
        return "review queue not measurable (no sleep_proposals table)"
    total = sum(by_kind.values())
    if not total:
        return "0 proposals waiting"
    top = ", ".join(f"{kind} {n}" for kind, n in list(by_kind.items())[:3])
    return f"{total} proposals waiting ({top})"


def snapshot(conn: sqlite3.Connection) -> dict[str, Any]:
    """Every gate metric this module owns, each keyed by the name its predicate describes."""
    out: dict[str, Any] = {
        "active_never_used_share": active_never_used_share(conn),
        "cold_state_share": cold_state_share(conn),
        "active_used_30d_share": active_used_30d_share(conn),
        "proposals_waiting_by_kind": proposals_waiting_by_kind(conn),
    }
    for name in ("pruning_regret", "co_used_edges", "proposals_waiting", "write_context_queue"):
        out[name] = _scalar(conn, QUERIES[name])
    return out
