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
