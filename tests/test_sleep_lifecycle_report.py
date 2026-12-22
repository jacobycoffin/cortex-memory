"""Item 240: an apply sweep names the window it used and the state each memory moved to.

The failure this pins: `sleep_runs` carried only a total `applied_changes`, so 121 memories
cooled in one night was indistinguishable from 121 proposals that were never applied. The run
report must record `cold_after_days`/`archive_after_days` and the split by target state, and
those values must survive into `sleep_runs.report_json` for the snapshot to read.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from tests._bootstrap import ROOT  # noqa: F401  (loads the package as ``cortex``)

from cortex.sleep import SleepConfig, run_sleep
from cortex.store import CortexStore


class SleepLifecycleReportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = CortexStore(Path(self.tmp.name) / "cortex.db")

    def tearDown(self) -> None:
        self.store.close()
        self.tmp.cleanup()

    def _old_note(self) -> str:
        memory_id, _ = self.store.add_memory(
            "A throwaway note about a draft that was never finished.",
            kind="semantic",
            source_category="USER_STATED",
        )
        old = (datetime.now(timezone.utc) - timedelta(days=400)).isoformat()
        with self.store.transaction() as conn:
            conn.execute("UPDATE memories SET created_at=?, updated_at=? WHERE id=?",
                         (old, old, memory_id))
        return memory_id

    def test_apply_reports_window_and_split_by_state(self) -> None:
        memory_id = self._old_note()
        report = run_sleep(self.store, SleepConfig(mode="apply", cold_after_days=90,
                                                   archive_after_days=180))
        self.assertEqual(report["cold_after_days"], 90)
        self.assertEqual(report["archive_after_days"], 180)
        self.assertEqual(report["lifecycle_applied"], 1)
        self.assertEqual(report["lifecycle_applied_by_state"], {"cold": 1})
        self.assertEqual(report["applied_changes"], 1)

        with self.store._lock:
            row = self.store._conn.execute(
                "SELECT report_json, applied_changes FROM sleep_runs WHERE run_id=?",
                (report["run_id"],),
            ).fetchone()
            state = self.store._conn.execute(
                "SELECT state FROM memories WHERE id=?", (memory_id,)
            ).fetchone()
        stored = json.loads(row["report_json"])
        self.assertEqual(stored["cold_after_days"], 90)
        self.assertEqual(stored["lifecycle_applied"], 1)
        self.assertEqual(stored["lifecycle_applied_by_state"], {"cold": 1})
        self.assertEqual(row["applied_changes"], 1)
        self.assertEqual(state["state"], "cold")

    def test_shadow_reports_the_window_and_applies_nothing(self) -> None:
        self._old_note()
        report = run_sleep(self.store, SleepConfig(mode="shadow", cold_after_days=120,
                                                   archive_after_days=240))
        self.assertEqual(report["cold_after_days"], 120)
        self.assertEqual(report["archive_after_days"], 240)
        self.assertEqual(report["lifecycle_candidates"], 1)
        self.assertEqual(report["lifecycle_applied"], 0)
        self.assertEqual(report["lifecycle_applied_by_state"], {})
        self.assertEqual(report["applied_changes"], 0)


if __name__ == "__main__":
    unittest.main()
