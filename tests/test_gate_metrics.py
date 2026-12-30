"""Every gate metric must be pinned to the predicate its name promises (#226).

Two gates were measured by numbers that meant something else: ``cold_share`` was the never-used
share of *active* memories, not the cold share of the store, and ``pending_proposals`` counted a
table with no rows while the real review queue grew nightly. These tests are the pin: each number
is compared to a hand-counted predicate over a fixture built so the two readings *disagree*. If a
future change swaps one for the other, the divergence fixture fails instead of the gate quietly
closing on the wrong number.
"""

from __future__ import annotations

import itertools
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from tests._bootstrap import ROOT  # noqa: F401  (loads the package as ``cortex``)

from cortex import gate_metrics
from cortex.store import CortexStore

_IDS = itertools.count(1)


class GateMetricTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = CortexStore(Path(self.tmp.name) / "cortex.db")

    def tearDown(self) -> None:
        self.store.close()
        self.tmp.cleanup()

    # -- fixtures ---------------------------------------------------------------------------

    def _memory(self, text: str, *, state: str = "active") -> str:
        memory_id, _ = self.store.add_memory(
            text,
            kind="semantic",
            source_category="TOOL_VERIFIED",
            state=state,
        )
        return memory_id

    def _used(self, memory_id: str, *, at: str | None = None) -> None:
        with self.store.transaction() as conn:
            conn.execute(
                "INSERT INTO access_log(memory_id,event,created_at) VALUES(?,'used',?)",
                (memory_id, at or "2099-01-01T00:00:00Z"),
            )

    def _proposal(self, kind: str, status: str) -> None:
        with self.store.transaction() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO sleep_runs(run_id,mode,status,started_at,cutoff_at) "
                "VALUES('run-226','manual','done','2026-11-28T00:00:00Z',"
                "'2026-11-28T00:00:00Z')"
            )
            conn.execute(
                "INSERT INTO sleep_proposals(proposal_id,run_id,kind,status,rationale,created_at) "
                "VALUES(?, 'run-226', ?, ?, 'fixture', '2026-11-28T00:00:00Z')",
                (f"p-{kind}-{status}-{next(_IDS)}", kind, status),
            )

    def _write_decision(self, decision: str) -> None:
        with self.store.transaction() as conn:
            conn.execute(
                """INSERT INTO memory_write_decisions(
                       decision_id,candidate_hash,kind,source_type,context_mode,reusable_score,
                       durability,quality_flags_json,contradiction_ids_json,
                       independently_understandable,decision,reason,created_at)
                   VALUES(?,?,'semantic','conversation','standalone',0.5,'durable','[]','[]',
                          1,?,'fixture','2026-11-28T00:00:00Z')""",
                (f"d-{next(_IDS)}", f"h-{next(_IDS)}", decision),
            )

    # -- the two readings that used to share a name -----------------------------------------

    def test_never_used_share_and_cold_state_share_are_different_questions(self) -> None:
        """Fixture built so the readings disagree: 2 of 5 active never used, 2 of 10 cold."""
        used = [self._memory(f"used {i}") for i in range(3)]
        for memory_id in used:
            self._used(memory_id)
        for i in range(2):
            self._memory(f"never used {i}")
        for i in range(2):
            self._memory(f"cold {i}", state="cold")
        for i in range(3):
            self._memory(f"archived {i}", state="archived")

        conn = self.store._conn
        self.assertEqual(gate_metrics.active_never_used_share(conn), 0.4)
        self.assertEqual(gate_metrics.cold_state_share(conn), 0.2)
        self.assertNotEqual(
            gate_metrics.active_never_used_share(conn),
            gate_metrics.cold_state_share(conn),
            "a single number cannot answer both 'how much of the store is cold' "
            "and 'how much of the active store was never used'",
        )

    def test_active_share_denominator_is_active_memories_not_the_whole_store(self) -> None:
        self._memory("only active")
        for i in range(4):
            self._memory(f"cold {i}", state="cold")
        # 1 active never used; if the denominator were the whole store this would read 0.2
        self.assertEqual(gate_metrics.active_never_used_share(self.store._conn), 1.0)

    def test_used_30d_share_ignores_a_use_older_than_the_window(self) -> None:
        fresh, stale = self._memory("fresh"), self._memory("stale")
        self._used(fresh, at="2099-01-01T00:00:00Z")
        self._used(stale, at="2001-01-01T00:00:00Z")
        # Both have a `used` event, so the never-used share is 0 ...
        self.assertEqual(gate_metrics.active_never_used_share(self.store._conn), 0.0)
        # ... and only one is inside the 30-day window.
        self.assertEqual(gate_metrics.active_used_30d_share(self.store._conn), 0.5)

    # -- the proposal queue the digest reported empty ----------------------------------------

    def test_proposal_queue_reads_sleep_proposals_split_by_kind(self) -> None:
        self._proposal("context_review", "proposed")
        self._proposal("context_review", "proposed")
        self._proposal("association_reinforcement", "proposed")
        self._proposal("context_review", "expired")

        conn = self.store._conn
        self.assertEqual(gate_metrics.proposals_waiting(conn), 3)
        self.assertEqual(
            gate_metrics.proposals_waiting_by_kind(conn),
            {"context_review": 2, "association_reinforcement": 1},
        )
        self.assertEqual(gate_metrics.waiting_sentence(conn),
                         "3 proposals waiting (context_review 2, association_reinforcement 1)")

    def test_write_context_queue_is_not_the_proposal_queue(self) -> None:
        self._proposal("context_review", "proposed")
        self._write_decision("created")
        self._write_decision("needs_context")

        conn = self.store._conn
        self.assertEqual(gate_metrics.proposals_waiting(conn), 1)
        self.assertEqual(gate_metrics.write_context_queue(conn), 1)
        self.assertEqual(gate_metrics.proposals_waiting_by_kind(conn), {"context_review": 1})

    # -- names, counters and absence ---------------------------------------------------------

    def test_absence_is_none_never_zero(self) -> None:
        """A table that does not exist reads 'not measurable', not 'the queue is empty'."""
        bare = sqlite3.connect(":memory:")
        try:
            snap = gate_metrics.snapshot(bare)
            for name in ("active_never_used_share", "cold_state_share", "active_used_30d_share",
                         "pruning_regret", "co_used_edges", "proposals_waiting",
                         "proposals_waiting_by_kind", "write_context_queue"):
                self.assertIsNone(snap[name], f"{name} reported a value on an empty schema")
            self.assertIn("not measurable", gate_metrics.waiting_sentence(bare))
        finally:
            bare.close()

    def test_one_use_events_counts_once_per_memory(self) -> None:
        memory_id = self._memory("used twice")
        self._used(memory_id, at="2099-01-01T00:00:00Z")
        self._used(memory_id, at="2099-01-02T00:00:00Z")
        conn = self.store._conn
        self.assertEqual(gate_metrics.active_never_used_share(conn), 0.0)
        self.assertEqual(gate_metrics.active_used_30d_share(conn), 1.0)

    def test_edge_count_names_its_relation(self) -> None:
        left, right = self._memory("left"), self._memory("right")
        with self.store.transaction() as conn:
            for relation in ("co_used", "supports"):
                conn.execute(
                    "INSERT INTO edges(src_id,dst_id,relation,created_at,last_reinforced_at) "
                    "VALUES(?,?,?,'2026-11-28T00:00:00Z','2026-11-28T00:00:00Z')",
                    (left, right, relation),
                )
        self.assertEqual(gate_metrics.snapshot(self.store._conn)["co_used_edges"], 1)

    def test_every_snapshot_key_has_a_printed_predicate(self) -> None:
        """A metric without a sentence is a number nobody can hold to its gate."""
        snap = gate_metrics.snapshot(self.store._conn)
        self.assertEqual(set(snap), set(gate_metrics.PREDICATES))
        for name, predicate in gate_metrics.PREDICATES.items():
            self.assertTrue(predicate.strip(), f"{name} has no predicate")


class GatePhraseTests(unittest.TestCase):
    """Item 234: the phrase a roadmap prints must resolve to one predicate, and only one (#234).

    ``used-in-30-days`` had two live readings on the same day -- 7.6% of active memories and
    31.8% of injected slots. Both are true; only one is the gate. These tests pin the gate to the
    store reading, so a version cannot close on the slot reading because it happens to pass.
    """

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = CortexStore(Path(self.tmp.name) / "cortex.db")

    def tearDown(self) -> None:
        self.store.close()
        self.tmp.cleanup()

    def _memory(self, text: str, *, state: str = "active") -> str:
        memory_id, _ = self.store.add_memory(
            text, kind="semantic", source_category="TOOL_VERIFIED", state=state,
        )
        return memory_id

    def _used(self, memory_id: str, *, at: str = "2099-01-01T00:00:00Z") -> None:
        with self.store.transaction() as conn:
            conn.execute(
                "INSERT INTO access_log(memory_id,event,created_at) VALUES(?,'used',?)",
                (memory_id, at),
            )

    def test_the_phrase_resolves_to_active_memories_not_the_whole_store(self) -> None:
        """4 active (2 used in window), 6 cold (all used in window).

        Store reading = 2/4 = 0.5. Whole-store reading would be 8/10 = 0.8, and the cold rows
        must not enter either side of the fraction.
        """
        for i in range(2):
            self._used(self._memory(f"active used {i}"))
        for i in range(2):
            self._memory(f"active unused {i}")
        for i in range(6):
            self._used(self._memory(f"cold used {i}", state="cold"))

        gate = gate_metrics.gate_value(self.store._conn, "used-in-30-days")
        assert gate is not None
        self.assertEqual(gate["denominator"], 4)
        self.assertEqual(gate["numerator"], 2)
        self.assertEqual(gate["value"], 0.5)
        self.assertEqual(gate["metric"], "active_used_30d_share")
        self.assertEqual(gate["predicate"], gate_metrics.PREDICATES["active_used_30d_share"])

    def test_a_failing_gate_says_fail_and_shows_its_counts(self) -> None:
        self._used(self._memory("the one used memory"))
        for i in range(4):
            self._memory(f"unused {i}")
        gate = gate_metrics.gate_value(self.store._conn, "used-in-30-days")
        assert gate is not None
        self.assertFalse(gate["passes"])
        self.assertIn("FAIL", gate["sentence"])
        self.assertIn("1/5", gate["sentence"])
        self.assertIn("20.0%", gate["sentence"])

    def test_the_threshold_is_the_roadmaps_thirty_percent(self) -> None:
        # Item 245: the verdict is taken on the frozen cohort, so the ten memories have to have
        # been active on day 0 - a memory created this morning was not.
        for i in range(3):
            memory_id = self._memory(f"used {i}")
            self._backdate(memory_id)
            self._used(memory_id)
        for i in range(7):
            self._backdate(self._memory(f"unused {i}"))
        gate = gate_metrics.gate_value(self.store._conn, "used-in-30-days")
        assert gate is not None
        self.assertEqual(gate["threshold"], 0.30)
        self.assertEqual(gate["value"], 0.3)
        self.assertEqual(gate["frozen"]["denominator"], 10)
        self.assertTrue(gate["passes"], "3/10 is exactly the gate; it passes, it does not tie")

    def _backdate(self, memory_id: str, days: int = 40) -> None:
        with self.store.transaction() as conn:
            conn.execute(
                "UPDATE memories SET created_at=? WHERE id=?",
                ((datetime.now(timezone.utc) - timedelta(days=days)).isoformat(), memory_id),
            )

    def test_an_unmeasurable_gate_is_not_a_pass(self) -> None:
        bare = sqlite3.connect(":memory:")
        try:
            self.assertIsNone(gate_metrics.gate_value(bare, "used-in-30-days"))
        finally:
            bare.close()

    def test_an_unknown_phrase_is_not_silently_mapped(self) -> None:
        self.assertIsNone(gate_metrics.gate_value(self.store._conn, "used-in-7-days"))

    def test_every_gate_names_a_metric_that_has_a_predicate(self) -> None:
        for phrase, spec in gate_metrics.GATES.items():
            self.assertIn(spec["metric"], gate_metrics.PREDICATES, f"{phrase} points nowhere")
            self.assertIn(spec["numerator"], gate_metrics.QUERIES, f"{phrase} has no count")
            self.assertTrue(spec["version"], f"{phrase} belongs to no version")
            self.assertTrue(spec["not"].strip(), f"{phrase} does not say what it is not")

    def test_the_roadmaps_0_9_phrase_is_the_one_defined_here(self) -> None:
        """The roadmap prints the phrase; this module must know it, or the gate is decorative."""
        self.assertEqual(gate_metrics.gates_for_version("0.9"), ["used-in-30-days"])


class FrozenCohortTests(unittest.TestCase):
    """Item 245: the 0.9 verdict is taken on the memories that WERE active, not on the survivors.

    Measured 2026-12-28: the live share read 12.5% (280/2,242) against 10.0% (283/2,803) a week
    earlier while active_used_30d FELL by 3 -- 691 actives were cooled in seven nights and a
    memory used 20 days ago that is then cooled leaves both halves of the fraction. These tests
    pin the verdict to a frozen cohort so demotion alone cannot close 0.9, and keep the live
    reading printed beside it.
    """

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = CortexStore(Path(self.tmp.name) / "cortex.db")
        self.now = datetime.now(timezone.utc)

    def tearDown(self) -> None:
        self.store.close()
        self.tmp.cleanup()

    def _ago(self, days: int) -> str:
        return (self.now - timedelta(days=days)).isoformat()

    def _memory(self, text: str) -> str:
        memory_id, _ = self.store.add_memory(
            text, kind="semantic", source_category="TOOL_VERIFIED", state="active",
        )
        return memory_id

    def _backdate(self, memory_id: str, days: int = 40) -> None:
        """Make the memory have existed on day 0 of the window."""
        with self.store.transaction() as conn:
            conn.execute(
                "UPDATE memories SET created_at=? WHERE id=?", (self._ago(days), memory_id),
            )

    def _used(self, memory_id: str, *, days_ago: int = 3) -> None:
        with self.store.transaction() as conn:
            conn.execute(
                "INSERT INTO access_log(memory_id,event,created_at) VALUES(?,'used',?)",
                (memory_id, self._ago(days_ago)),
            )

    def _cool(self, memory_id: str, *, days_ago: int = 5) -> None:
        with self.store.transaction() as conn:
            conn.execute(
                "INSERT INTO lifecycle_events(memory_id,from_state,to_state,reason,created_at) "
                "VALUES(?, 'active', 'cold', 'nightly sweep', ?)",
                (memory_id, self._ago(days_ago)),
            )
            conn.execute("UPDATE memories SET state='cold' WHERE id=?", (memory_id,))

    def test_a_cooled_memory_used_in_the_window_is_credited_to_the_cohort(self) -> None:
        gone = self._memory("used then cooled")
        self._backdate(gone)
        self._used(gone, days_ago=2)
        self._cool(gone, days_ago=1)
        self._backdate(self._memory("still active, never used"))

        gate = gate_metrics.gate_value(self.store._conn, "used-in-30-days")
        assert gate is not None
        # The live reading loses the memory from both halves of the fraction.
        self.assertEqual(gate["numerator"], 0)
        self.assertEqual(gate["denominator"], 1)
        self.assertEqual(gate["value"], 0.0)
        # The cohort keeps it: it was active on day 0 and it was used inside the window.
        self.assertEqual(gate["frozen"]["numerator"], 1)
        self.assertEqual(gate["frozen"]["denominator"], 2)
        self.assertEqual(gate["frozen"]["value"], 0.5)
        self.assertEqual(gate["frozen"]["demoted"], 1)
        self.assertEqual(gate["frozen"]["demoted_used"], 1)
        self.assertEqual(gate["gate_value"], 0.5)

    def test_a_gain_that_came_only_from_demotion_cannot_close_the_gate(self) -> None:
        """Ten actives on day 0: 2 used and kept, 8 unused and cooled. Live 2/2, cohort 2/10."""
        for i in range(2):
            memory_id = self._memory(f"kept used {i}")
            self._backdate(memory_id)
            self._used(memory_id)
        for i in range(8):
            memory_id = self._memory(f"cooled unused {i}")
            self._backdate(memory_id)
            self._cool(memory_id)

        gate = gate_metrics.gate_value(self.store._conn, "used-in-30-days")
        assert gate is not None
        self.assertEqual(gate["value"], 1.0, "the live share reads 100% after the sweep")
        self.assertEqual(gate["gate_value"], 0.2, "the cohort reads the 20% that were used")
        self.assertFalse(gate["passes"], "demotion raised the live share and must not close the gate")
        self.assertIn("100.0%", gate["sentence"])
        self.assertIn("frozen cohort 20.0%", gate["sentence"])
        self.assertIn("8 of them demoted since", gate["sentence"])

    def test_a_memory_created_inside_the_window_is_not_in_the_cohort(self) -> None:
        self._used(self._memory("brand new"))
        gate = gate_metrics.gate_value(self.store._conn, "used-in-30-days")
        assert gate is not None
        self.assertEqual(gate["value"], 1.0)
        self.assertIsNone(gate["frozen"], "no memory was active on day 0, so there is no cohort")
        self.assertFalse(gate["passes"], "an unmeasurable cohort is not a pass")
        self.assertIn("not measurable", gate["sentence"])

    def test_state_at_takes_the_latest_transition_at_or_before_the_day(self) -> None:
        events = [
            ("active", "cold", self.now - timedelta(days=10)),
            ("cold", "active", self.now - timedelta(days=2)),
        ]
        day = self.now - timedelta(days=30)
        # Before every event it is the state the earliest event left: `from_state`.
        self.assertEqual(gate_metrics.state_at(events, "active", None, day), "active")
        self.assertEqual(gate_metrics.state_at(events, "active", None, self.now - timedelta(days=5)), "cold")
        self.assertEqual(gate_metrics.state_at(events, "active", None, self.now - timedelta(days=1)), "active")
        self.assertEqual(gate_metrics.state_at(None, "active", None, day), "active")
        # No events, non-active now: updated_at is the only clock. Moved after the day => it was
        # active on the day and left during the window.
        self.assertEqual(
            gate_metrics.state_at(None, "archived", self.now - timedelta(days=1), day), "active")
        self.assertEqual(
            gate_metrics.state_at(None, "archived", self.now - timedelta(days=40), day), "archived")

    def test_the_snapshot_carries_the_frozen_share_beside_the_live_one(self) -> None:
        for i in range(2):
            memory_id = self._memory(f"used {i}")
            self._backdate(memory_id)
            self._used(memory_id)
        for i in range(8):
            memory_id = self._memory(f"unused {i}")
            self._backdate(memory_id)
            self._cool(memory_id)
        snap = gate_metrics.snapshot(self.store._conn)
        self.assertEqual(snap["active_used_30d_share"], 1.0)
        self.assertEqual(snap["frozen_cohort_used_30d_share"], 0.2)
        self.assertIn("frozen_cohort_used_30d_share", gate_metrics.PREDICATES)


class FrozenCohortCeilingTests(unittest.TestCase):
    """Item 246: the most the frozen-cohort gate could read at today's retrieval volume.

    A ``used`` event is only written for a memory the turn injected, so every credited memory
    was surfaced first. The share is bounded above by (cohort members with any access event in
    the window) / (cohort). When that ceiling is under the gate, no attribution fix can close it
    and the gate can only move by surfacing more distinct memories or being restated.
    """

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = CortexStore(Path(self.tmp.name) / "cortex.db")
        self.now = datetime.now(timezone.utc)

    def tearDown(self) -> None:
        self.store.close()
        self.tmp.cleanup()

    def _ago(self, days: int) -> str:
        return (self.now - timedelta(days=days)).isoformat()

    def _memory(self, text: str, *, in_cohort: bool = True) -> str:
        memory_id, _ = self.store.add_memory(
            text, kind="semantic", source_category="TOOL_VERIFIED", state="active",
        )
        if in_cohort:
            with self.store.transaction() as conn:
                conn.execute("UPDATE memories SET created_at=? WHERE id=?", (self._ago(40), memory_id))
        return memory_id

    def _event(self, memory_id: str, event: str, *, days_ago: int = 3) -> None:
        with self.store.transaction() as conn:
            conn.execute(
                "INSERT INTO access_log(memory_id,event,created_at) VALUES(?,?,?)",
                (memory_id, event, self._ago(days_ago)),
            )

    def _cool(self, memory_id: str) -> None:
        with self.store.transaction() as conn:
            conn.execute(
                "INSERT INTO lifecycle_events(memory_id,from_state,to_state,reason,created_at) "
                "VALUES(?, 'active', 'cold', 'nightly sweep', ?)",
                (memory_id, self._ago(5)),
            )
            conn.execute("UPDATE memories SET state='cold' WHERE id=?", (memory_id,))

    def test_ceiling_is_surfaced_over_cohort_and_sits_above_the_credited_share(self) -> None:
        for i in range(4):
            memory_id = self._memory(f"injected {i}")
            self._event(memory_id, "injected")
        for i in range(2):
            self._event(self._memory(f"used {i}"), "used")
        for i in range(4):
            self._memory(f"never surfaced {i}")

        ceiling = gate_metrics.frozen_cohort_ceiling(self.store._conn)
        assert ceiling is not None
        gate = gate_metrics.gate_value(self.store._conn, "used-in-30-days")
        assert gate is not None
        self.assertEqual(ceiling["cohort"], 10)
        self.assertEqual(ceiling["surfaced"], 6, "4 injected + 2 used, distinct")
        self.assertEqual(ceiling["ceiling"], 0.6)
        self.assertEqual(gate["frozen"]["numerator"], 2)
        self.assertEqual(gate["frozen"]["value"], 0.2)
        self.assertTrue(ceiling["reachable"], "0.6 clears the 0.30 threshold")
        self.assertLessEqual(gate["frozen"]["value"], ceiling["ceiling"])

    def test_a_ceiling_under_the_gate_means_no_attribution_fix_can_close_it(self) -> None:
        used = self._memory("used")
        self._event(used, "used")
        self._event(used, "injected")
        self._event(self._memory("surfaced, not credited"), "injected")
        for i in range(8):
            self._memory(f"never surfaced {i}")

        ceiling = gate_metrics.frozen_cohort_ceiling(self.store._conn)
        assert ceiling is not None
        gate = gate_metrics.gate_value(self.store._conn, "used-in-30-days")
        assert gate is not None
        self.assertEqual(ceiling["ceiling"], 0.2, "2 of 10 surfaced")
        self.assertEqual(ceiling["threshold"], 0.3)
        self.assertFalse(ceiling["reachable"], "even perfect credit gives 20% against a 30% gate")
        self.assertFalse(gate["passes"])

    def test_a_cohort_member_surfaced_then_cooled_still_counts_toward_the_ceiling(self) -> None:
        gone = self._memory("surfaced then cooled")
        self._event(gone, "injected")
        self._event(gone, "used")
        self._cool(gone)
        self._memory("untouched")

        ceiling = gate_metrics.frozen_cohort_ceiling(self.store._conn)
        assert ceiling is not None
        self.assertEqual(ceiling["cohort"], 2, "the cooled memory was active on day 0")
        self.assertEqual(ceiling["surfaced"], 1)
        self.assertEqual(ceiling["ceiling"], 0.5)

    def test_an_event_from_before_the_window_or_outside_the_cohort_does_not_count(self) -> None:
        old_surface = self._memory("surfaced before the window")
        self._event(old_surface, "injected", days_ago=45)
        self._event(self._memory("brand new, not a cohort member", in_cohort=False), "injected")
        self._memory("untouched")

        ceiling = gate_metrics.frozen_cohort_ceiling(self.store._conn)
        assert ceiling is not None
        self.assertEqual(ceiling["surfaced"], 0, "neither event can have produced a used credit")
        self.assertEqual(ceiling["ceiling"], 0.0)
        self.assertFalse(ceiling["reachable"])

    def test_no_cohort_is_none_never_zero(self) -> None:
        self._event(self._memory("brand new", in_cohort=False), "used")
        self.assertIsNone(gate_metrics.frozen_cohort_ceiling(self.store._conn))

    def test_the_snapshot_carries_the_ceiling_beside_the_share(self) -> None:
        self._event(self._memory("used"), "used")
        for i in range(4):
            self._memory(f"never surfaced {i}")
        snap = gate_metrics.snapshot(self.store._conn)
        self.assertEqual(snap["frozen_cohort_used_30d_share"], 0.2)
        self.assertEqual(snap["frozen_cohort_used_30d_ceiling"], 0.2)
        self.assertIn("frozen_cohort_used_30d_ceiling", gate_metrics.PREDICATES)
