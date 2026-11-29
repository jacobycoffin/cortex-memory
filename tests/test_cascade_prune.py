"""Cascade prune: preview computes redactions, apply archives, verify proves it."""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from tests._bootstrap import ROOT  # noqa: F401

from cortex.cascade_prune import (
    MIN_RARE_TOKENS,
    apply,
    database_fingerprint,
    preview,
    verify,
)
from cortex.store import CortexStore, content_hash, utc_now

TARGET_TEXT = "The Zephyrion-9 relay uses orbitalum keys for handshake."
CANDIDATE_TEXT = (
    "Ops notes: Zephyrion-9 relay rotates orbitalum keys every Friday; "
    "the office coffee machine is on floor three."
)
REMOVED_CLAUSE = "Ops notes: Zephyrion-9 relay rotates orbitalum keys every Friday;"
AFTER_TEXT = "the office coffee machine is on floor three."


def _filler(index: int) -> str:
    return f"filler note {index:04d} zqx{index:04d} uniqueterm{index:04d}"


class CascadePruneTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = CortexStore(Path(self.tmp.name) / "cortex.db")
        self._seed_fillers(600)

    def tearDown(self) -> None:
        self.store.close()
        self.tmp.cleanup()

    # ------------------------------------------------------------------ fixtures

    def _seed_fillers(self, count: int) -> None:
        """Write a corpus large enough for 0.5% rarity to be meaningful.

        Direct inserts keep the fixture fast; the content still passes through
        the real tokenizer used by preview.
        """

        now = utc_now()
        with self.store.transaction() as conn:
            for index in range(count):
                text = _filler(index)
                conn.execute(
                    """INSERT INTO memories(
                       id,kind,content,content_hash,created_at,updated_at,observed_at,state
                       ) VALUES(?,?,?,?,?,?,?,?)""",
                    (
                        f"filler-{index:04d}",
                        "semantic",
                        text,
                        content_hash(text),
                        now,
                        now,
                        now,
                        "active",
                    ),
                )

    def _target(self) -> str:
        memory_id, _ = self.store.add_memory(TARGET_TEXT, kind="semantic")
        return memory_id

    def _candidate(self) -> str:
        memory_id, _ = self.store.add_memory(CANDIDATE_TEXT, kind="operational")
        return memory_id

    def _unrelated(self) -> str:
        memory_id, _ = self.store.add_memory(_filler(9999), kind="semantic")
        return memory_id

    def _neighbour(self, anchor: str, text: str, relation: str = "related") -> str:
        memory_id, _ = self.store.add_memory(text, kind="semantic")
        self.assertTrue(self.store.add_edge(anchor, memory_id, relation, evidence_type="test"))
        return memory_id

    # ------------------------------------------------------------------ tests

    def test_preview_is_idempotent_and_writes_nothing(self) -> None:
        target = self._target()
        self._candidate()
        self._neighbour(target, "The espresso grinder needs descaling on Tuesdays.")

        before = database_fingerprint(self.store)
        first = preview(self.store, target)
        second = preview(self.store, target)
        after = database_fingerprint(self.store)

        self.assertEqual(first, second)
        self.assertEqual(before, after)
        self.assertEqual(first["writes"], 0)
        self.assertFalse(
            any(name.startswith("prune_") for name, count in after["counts"].items() if count),
            "preview must not create prune bookkeeping rows",
        )

    def test_token_overlap_candidate_found_for_shared_rare_subject(self) -> None:
        target = self._target()
        candidate = self._candidate()

        payload = preview(self.store, target)
        by_id = {item["memory_id"]: item for item in payload["cascade_candidates"]}
        self.assertIn(candidate, by_id)
        item = by_id[candidate]
        self.assertIn("rare_token_overlap", item["reasons"])
        self.assertGreaterEqual(len(item["shared_rare_tokens"]), MIN_RARE_TOKENS)
        self.assertEqual(item["before"], self.store.get_memory(candidate)["content"])
        self.assertEqual(item["after"], AFTER_TEXT)
        self.assertEqual(item["removed"], [REMOVED_CLAUSE])

    def test_unrelated_memory_is_not_proposed(self) -> None:
        target = self._target()
        unrelated = self._unrelated()

        ids = {item["memory_id"] for item in preview(self.store, target)["cascade_candidates"]}
        self.assertNotIn(unrelated, ids)
        # Every proposal must have a concrete reason; no silent similarity guesses.
        for item in preview(self.store, target)["cascade_candidates"]:
            self.assertTrue(item["reasons"])
            self.assertIn("before", item)
            self.assertIn("after", item)

    def test_two_hop_neighbour_is_proposed_with_a_hop(self) -> None:
        target = self._target()
        mid = self._neighbour(target, "The loading dock badge reader was replaced.")
        far = self._neighbour(mid, "Quarterly fire drill scheduling lives in the annex.")

        payload = preview(self.store, target)
        by_id = {item["memory_id"]: item for item in payload["cascade_candidates"]}
        self.assertEqual(by_id[mid]["hop"], 1)
        self.assertEqual(by_id[far]["hop"], 2)
        self.assertEqual(by_id[far]["action"], "none")

    def test_apply_archives_target_and_supersedes_candidate(self) -> None:
        target = self._target()
        candidate = self._candidate()
        self._neighbour(target, "The espresso grinder needs descaling on Tuesdays.")

        plan = preview(self.store, target)
        item = next(c for c in plan["cascade_candidates"] if c["memory_id"] == candidate)
        result = apply(self.store, target, approved=[candidate], actor="test-operator")

        self.assertTrue(result["verification"]["verified"])
        self.assertEqual(result["verification"]["checks"][0]["name"], "target_not_recallable")

        archived = self.store.get_memory(target)
        self.assertIsNotNone(archived, "the target row must still exist")
        self.assertEqual(archived["state"], "archived")

        old_candidate = self.store.get_memory(candidate)
        self.assertIsNotNone(old_candidate)
        self.assertEqual(old_candidate["state"], "archived")

        with self.store._lock:
            new_rows = self.store._conn.execute(
                "SELECT id, content, state FROM memories WHERE supersedes_id=?",
                (candidate,),
            ).fetchall()
            versions = self.store._conn.execute(
                "SELECT COUNT(*) AS n FROM memory_versions WHERE memory_id=?", (target,)
            ).fetchone()["n"]
            run = self.store._conn.execute(
                "SELECT * FROM prune_runs WHERE run_id=?", (result["run_id"],)
            ).fetchone()
            decisions = self.store._conn.execute(
                "SELECT candidate_id, decision, after_text FROM prune_candidates WHERE run_id=?",
                (result["run_id"],),
            ).fetchall()
        self.assertEqual(len(new_rows), 1, "exactly one superseding row is written")
        self.assertEqual(new_rows[0]["content"], item["after"])
        self.assertEqual(new_rows[0]["state"], "active")
        self.assertGreaterEqual(versions, 2, "archive keeps the version history")
        self.assertEqual(run["status"], "applied")
        self.assertEqual(run["actor"], "test-operator")
        self.assertEqual({row["candidate_id"]: row["decision"] for row in decisions}[candidate], "superseded")
        self.assertEqual(
            {row["candidate_id"]: row["after_text"] for row in decisions}[candidate], AFTER_TEXT
        )

    def test_verification_catches_a_deliberately_incomplete_prune(self) -> None:
        target = self._target()
        candidate = self._candidate()
        result = apply(self.store, target, approved=[candidate], actor="test-operator")
        self.assertTrue(result["verification"]["verified"])

        # A second active memory still carries the removed clause: the prune is
        # incomplete, and verify must say so rather than trusting the run row.
        straggler, _ = self.store.add_memory(
            f"Audit trail: {REMOVED_CLAUSE} retained by a stale importer.",
            kind="operational",
        )
        verification = verify(self.store, result["run_id"])

        self.assertFalse(verification["verified"])
        clause_check = next(
            check for check in verification["checks"]
            if check["name"] == "removed_clauses_absent_from_active_recall"
        )
        self.assertFalse(clause_check["ok"])
        self.assertIn(straggler, [entry["memory_id"] for entry in clause_check["detail"]["stragglers"]])

    def test_verification_catches_a_revived_target(self) -> None:
        target = self._target()
        candidate = self._candidate()
        result = apply(self.store, target, approved=[candidate], actor="test-operator")

        with self.store.transaction() as conn:
            conn.execute("UPDATE memories SET state='active' WHERE id=?", (target,))
        verification = verify(self.store, result["run_id"])
        self.assertFalse(verification["verified"])
        self.assertFalse(verification["checks"][0]["ok"])

    def test_second_apply_on_same_run_is_a_noop(self) -> None:
        target = self._target()
        candidate = self._candidate()
        first = apply(self.store, target, approved=[candidate], actor="test-operator")
        before = database_fingerprint(self.store)

        second = apply(self.store, target, approved=[candidate], run_id=first["run_id"], actor="test-operator")
        after = database_fingerprint(self.store)

        self.assertTrue(second["already_applied"])
        self.assertEqual(second["writes"], 0)
        self.assertEqual(before, after)
        with self.store._lock:
            decisions = self.store._conn.execute(
                "SELECT COUNT(*) AS n FROM prune_candidates WHERE run_id=?", (first["run_id"],)
            ).fetchone()["n"]
            rows = self.store._conn.execute(
                "SELECT COUNT(*) AS n FROM memories WHERE supersedes_id=?", (candidate,)
            ).fetchone()["n"]
        self.assertEqual(decisions, 1)
        self.assertEqual(rows, 1)

    def test_database_fingerprint_is_stable_read_only(self) -> None:
        self._target()
        first = database_fingerprint(self.store)
        second = database_fingerprint(self.store)
        self.assertEqual(first, second)
        self.assertEqual(len(first["sha256"]), 64)


if __name__ == "__main__":
    unittest.main()
