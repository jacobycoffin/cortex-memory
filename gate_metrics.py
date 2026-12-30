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
from datetime import datetime, timedelta, timezone
from typing import Any

# The predicate each name promises, in one sentence. Kept next to the SQL so the two are read
# together, and asserted by tests/test_gate_metrics.py.
PREDICATES: dict[str, str] = {
    "active_never_used_share": "active memories with no used event / active memories",
    "cold_state_share": "memories in state='cold' / all memories",
    "active_used_30d_share": "active memories used in the last 30 days / active memories",
    "frozen_cohort_used_30d_share": (
        "memories active 30 days ago that were used in the last 30 days / memories active "
        "30 days ago, whatever state they are in now"
    ),
    "frozen_cohort_used_30d_ceiling": (
        "memories active 30 days ago with any access event in the last 30 days / memories active "
        "30 days ago -- the most frozen_cohort_used_30d_share could read if every one of them "
        "were credited used (a used event is only written for a memory the turn injected)"
    ),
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


# Item 245: `active_used_30d_share` has a moving denominator, and the nightly sweep moves it.
# Measured 2026-12-28: the live share read 12.5% (280/2,242) against 10.0% (283/2,803) a week
# earlier while the numerator FELL by 3 -- the share rose because 691 actives were cooled in
# seven nights, and a memory used 20 days ago that is then cooled leaves both halves of the
# fraction. A gate that can be raised by demotion is not a gate on use. So the verdict is taken
# on a frozen cohort: the memories that were active on day 0 of the window, credited if they
# were used in the window no matter what state they are in now. The live reading is printed
# beside it, never instead of it.
WINDOW_DAYS = 30


def _parse_ts(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _lifecycle(conn: sqlite3.Connection) -> dict[str, list[tuple[str, str, datetime]]] | None:
    """memory_id -> [(from_state, to_state, at)] in order, or None when the table is absent."""
    try:
        rows = conn.execute(
            "select memory_id, from_state, to_state, created_at from lifecycle_events"
            " order by created_at, event_id"
        ).fetchall()
    except sqlite3.Error:
        return None
    events: dict[str, list[tuple[str, str, datetime]]] = {}
    for memory_id, from_state, to_state, created_at in rows:
        at = _parse_ts(created_at)
        if at is None:
            continue
        events.setdefault(memory_id, []).append((from_state, to_state, at))
    return events


def state_at(
    events: list[tuple[str, str, datetime]] | None,
    current_state: str,
    updated_at: datetime | None,
    at: datetime,
) -> str:
    """The state a memory was in at ``at``, from the only two records that carry a clock.

    - A memory with lifecycle events starts in the ``from_state`` of its earliest event and each
      event at or before ``at`` sets its state.
    - A memory with no events never logged a transition. It is still active if it is active now
      (a cooling or archival logs an event). Otherwise ``updated_at`` is the clock: it moved at or
      before ``at`` means the memory had already left active; it moved after means the memory was
      active at ``at`` and left inside the window.
    """
    if events:
        state = events[0][0]
        for _from_state, to_state, when in events:
            if when <= at:
                state = to_state
        return state
    if current_state == "active":
        return "active"
    if updated_at is not None and updated_at <= at:
        return current_state
    return "active"


def active_on(conn: sqlite3.Connection, day: datetime) -> set[str] | None:
    """Ids of memories that were in state='active' at ``day``. None when unreadable."""
    events = _lifecycle(conn)
    if events is None:
        return None
    try:
        rows = conn.execute("select id, state, created_at, updated_at from memories").fetchall()
    except sqlite3.Error:
        return None
    out: set[str] = set()
    for memory_id, state, created_at, updated_at in rows:
        made = _parse_ts(created_at)
        if made is None or made > day:
            continue
        if state_at(events.get(memory_id), state, _parse_ts(updated_at), day) == "active":
            out.add(memory_id)
    return out


def frozen_cohort_used_30d(
    conn: sqlite3.Connection, now: datetime | None = None, window_days: int = WINDOW_DAYS
) -> dict[str, Any] | None:
    """The 0.9 gate on a frozen cohort, with the live reading's churn accounted for.

    None when the cohort cannot be built (no lifecycle_events table, or no memory was active on
    day 0) -- an unmeasurable gate is not a pass.
    """
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    start = now - timedelta(days=window_days)
    cohort = active_on(conn, start)
    if not cohort:
        return None
    try:
        rows = conn.execute(
            "select memory_id, created_at from access_log where event='used' and created_at >= ?",
            (start.strftime("%Y-%m-%d"),),
        ).fetchall()
    except sqlite3.Error:
        return None
    used = set()
    for memory_id, created_at in rows:
        at = _parse_ts(created_at)
        if at is None or at < start or memory_id not in cohort:
            continue
        used.add(memory_id)
    try:
        states = dict(
            conn.execute("select id, state from memories").fetchall()
        )
    except sqlite3.Error:
        return None
    demoted = {memory_id for memory_id in cohort if states.get(memory_id) != "active"}
    return {
        "window_start": start.isoformat(),
        "numerator": len(used),
        "denominator": len(cohort),
        "value": round(len(used) / len(cohort), 3),
        "demoted": len(demoted),
        "demoted_used": len(demoted & used),
    }


def frozen_cohort_used_30d_share(conn: sqlite3.Connection) -> float | None:
    """The frozen-cohort reading alone, as a share, for the snapshot."""
    cohort = frozen_cohort_used_30d(conn)
    return cohort["value"] if cohort else None


def frozen_cohort_ceiling(
    conn: sqlite3.Connection, now: datetime | None = None, window_days: int = WINDOW_DAYS
) -> dict[str, Any] | None:
    """The most ``frozen_cohort_used_30d_share`` could read at this window's retrieval volume.

    Item 246. ``used`` is only ever written for a memory the turn had injected
    (``hermes_provider.py`` loops over the injected ``current_ids`` when it calls
    ``log_access(..., "used")``), so a cohort memory can be credited only if it was surfaced in
    the window. The share is therefore bounded above by (cohort members with any access event
    in the window) / (cohort). When that ceiling is under the gate threshold no improvement in
    attribution can close the gate: the number of distinct memories surfaced has to rise, or
    the gate has to be restated.

    None when the cohort cannot be built (same rule as the reading it bounds: an unmeasurable
    gate is not a pass). ``surfaced`` is the most generous count -- any access event, not only
    ``used`` -- because this is an upper bound, not a forecast.
    """
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    start = now - timedelta(days=window_days)
    cohort = active_on(conn, start)
    if not cohort:
        return None
    try:
        rows = conn.execute(
            "select memory_id, created_at from access_log where created_at >= ?",
            (start.strftime("%Y-%m-%d"),),
        ).fetchall()
    except sqlite3.Error:
        return None
    surfaced: set[str] = set()
    for memory_id, created_at in rows:
        at = _parse_ts(created_at)
        if at is None or at < start or memory_id not in cohort:
            continue
        surfaced.add(memory_id)
    threshold = float(GATES.get("used-in-30-days", {}).get("threshold", 0.30))
    ceiling = round(len(surfaced) / len(cohort), 3)
    return {
        "window_start": start.isoformat(),
        "cohort": len(cohort),
        "surfaced": len(surfaced),
        "ceiling": ceiling,
        "threshold": threshold,
        "reachable": ceiling >= threshold,
    }


# Item 234: the roadmap prints a version's gate as a phrase -- "used-in-30-days >= 30%" -- and
# on 2026-12-07 two readings of that phrase were live at once. The store read 274 of 3,585 active
# memories (7.6%, every active memory as the denominator); the scorecard read 114 of 358 injected
# slots (31.8%, only the slots a turn had room to offer). Same words, different questions, and one
# of them made 0.9 look closable. The phrase names the STORE reading: the gate is about how much
# of what Cortex knows it actually uses, not about how many of the few slots it could fit were
# used. The slot reading keeps its own name and its own denominator. This table is the only place
# that says which is which, so a version cannot close on the other one by accident.
GATES: dict[str, dict[str, Any]] = {
    "used-in-30-days": {
        "version": "0.9",
        "metric": "active_used_30d_share",
        "numerator": "active_used_30d_share",
        "denominator": ACTIVE,
        "threshold": 0.30,
        "comparison": ">=",
        "gate_on": "frozen_cohort_used_30d",
        "not": "slots injected in a turn that were then used (scorecard): different denominator, "
               "different question - never a substitute for this number. Nor the live share of "
               "today's active memories: its denominator is moved by the nightly cooling sweep, "
               "so it rises when memories are demoted (item 245) - printed beside the verdict, "
               "never the verdict",
    },
}


def gates_for_version(version: str) -> list[str]:
    """The gate phrases a version closes on, as written in the roadmap."""
    return [phrase for phrase, spec in GATES.items() if spec["version"] == version]


def gate_value(conn: sqlite3.Connection, phrase: str) -> dict[str, Any] | None:
    """Resolve a gate phrase to its number and verdict; ``None`` when it cannot be measured.

    ``None`` is not a pass. An unmeasurable gate stays open for the same reason an absent metric
    reads ``None`` instead of zero: "I could not look" must never close a rung. The returned
    ``sentence`` is printable as-is beside the gate, with the exact counts behind the share, so
    the reader can check the arithmetic instead of trusting a percentage.
    """
    spec = GATES.get(phrase)
    if spec is None:
        return None
    numerator = _scalar(conn, QUERIES[spec["numerator"]])
    denominator = _scalar(conn, spec["denominator"])
    if numerator is None or not denominator:
        return None
    threshold = float(spec["threshold"])
    value = round(numerator / denominator, 3)
    cohort = frozen_cohort_used_30d(conn)
    # Item 245: the verdict is taken on the frozen cohort when the gate names one, because the
    # live denominator is moved by demotion. A cohort that cannot be built is not a pass.
    gate_on = spec.get("gate_on")
    if gate_on:
        passes = bool(
            cohort is not None
            and (cohort["value"] >= threshold if spec["comparison"] == ">=" else cohort["value"] <= threshold)
        )
    else:
        passes = value >= threshold if spec["comparison"] == ">=" else value <= threshold
    if cohort is None:
        cohort_text = "frozen cohort not measurable (no memory was active on day 0 of the window)"
    else:
        cohort_text = (
            f"frozen cohort {cohort['value']:.1%} ({cohort['numerator']}/{cohort['denominator']} "
            f"active on {cohort['window_start'][:10]}, {cohort['demoted']} of them demoted since, "
            f"{cohort['demoted_used']} of those used)"
        )
    return {
        "phrase": phrase,
        "version": spec["version"],
        "metric": spec["metric"],
        "predicate": PREDICATES[spec["metric"]],
        "numerator": numerator,
        "denominator": denominator,
        "value": value,
        "threshold": threshold,
        "comparison": spec["comparison"],
        "not": spec["not"],
        "gate_on": gate_on,
        "gate_value": cohort["value"] if gate_on and cohort is not None else value,
        "frozen": cohort,
        "passes": passes,
        "sentence": (
            f"{phrase} = {value:.1%} of active memories ({numerator}/{denominator}), "
            f"{cohort_text}, "
            f"gate {spec['comparison']} {threshold:.0%}: {'PASS' if passes else 'FAIL'}"
        ),
    }


def snapshot(conn: sqlite3.Connection) -> dict[str, Any]:
    """Every gate metric this module owns, each keyed by the name its predicate describes."""
    out: dict[str, Any] = {
        "active_never_used_share": active_never_used_share(conn),
        "cold_state_share": cold_state_share(conn),
        "active_used_30d_share": active_used_30d_share(conn),
        "frozen_cohort_used_30d_share": frozen_cohort_used_30d_share(conn),
        "frozen_cohort_used_30d_ceiling": None,
        "proposals_waiting_by_kind": proposals_waiting_by_kind(conn),
    }
    for name in ("pruning_regret", "co_used_edges", "proposals_waiting", "write_context_queue"):
        out[name] = _scalar(conn, QUERIES[name])
    ceiling = frozen_cohort_ceiling(conn)
    out["frozen_cohort_used_30d_ceiling"] = ceiling["ceiling"] if ceiling else None
    return out
