"""The feature index is built from the text matching sees, not the raw import (#237).

``retrieval`` stopped scoring the vault importer's scaffolding at read time (#236),
but ``memory_features`` was still built at write time from the raw ``content``, so
``store.feature_search`` kept scoring ``tok:vault``, ``tok:path``, ``tok:section``
and their pairs on every query that mentioned them, and the scaffolding held the
first slots of ``semantic_features``' 48-token budget.

Two things are tested here: new memories are indexed from ``match_text``, and
``refeature`` can bring the existing rows onto the same view without touching the
stored content.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tests._bootstrap import ROOT  # noqa: F401  (loads the package as ``cortex``)

from cortex import refeature
from cortex.retrieval import match_text
from cortex.semantics import semantic_features
from cortex.store import CortexStore

VAULT_NOTE = (
    "Vault note: AdGuard Home Path: homelab/AdGuard Home.md Section: AdGuard Home › Notes"
    " - Router DHCP points clients to the Pi-hole resolver."
)


def features(store: CortexStore, memory_id: str) -> dict[str, float]:
    return {
        str(row[0]): float(row[1])
        for row in store._conn.execute(
            "SELECT feature, weight FROM memory_features WHERE memory_id=?", (memory_id,)
        )
    }


class IndexerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = CortexStore(Path(self.tmp.name) / "cortex.db")
        match_text.cache_clear()

    def tearDown(self) -> None:
        self.store.close()
        self.tmp.cleanup()

    def add(self, content: str) -> str:
        return self.store.add_memory(
            content=content, kind="semantic", source_type="vault",
            source_category="USER_EXPLICIT",
        )[0]

    def test_a_vault_import_is_not_indexed_with_its_template(self) -> None:
        stored = features(self.store, self.add(VAULT_NOTE))
        for scaffolding in ("tok:vault", "tok:note", "tok:path", "tok:section", "pair:vault:note:"):
            self.assertNotIn(scaffolding, stored)

    def test_the_note_s_own_words_are_indexed(self) -> None:
        stored = features(self.store, self.add(VAULT_NOTE))
        for word in ("tok:router", "tok:clients", "tok:pi-hole"):
            self.assertIn(word, stored)

    def test_plain_content_is_indexed_unchanged(self) -> None:
        content = "The dashboard runs on port 8100 and the vault is local."
        stored = features(self.store, self.add(content))
        self.assertEqual(stored, dict(semantic_features(content)))


class RefeatureTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.store = CortexStore(self.root / "cortex.db")
        match_text.cache_clear()
        self.ids = [
            self.store.add_memory(
                content=VAULT_NOTE, kind="semantic", source_type="vault",
                source_category="USER_EXPLICIT",
            )[0],
            self.store.add_memory(
                content="The dashboard runs on port 8100.", kind="semantic",
                source_type="user_turn", source_category="USER_EXPLICIT",
            )[0],
        ]
        # Put the store back in its pre-#237 state: features built from raw content.
        with self.store._conn:
            self.store._conn.execute("DELETE FROM memory_features")
            for memory_id in self.ids:
                content = self.store.get_memory(memory_id)["content"]
                self.store._conn.executemany(
                    "INSERT INTO memory_features(memory_id,feature,weight) VALUES(?,?,?)",
                    [(memory_id, f, w) for f, w in semantic_features(content).items()],
                )
            self.store._conn.execute("DELETE FROM feature_stats")
            self.store._conn.execute(
                "INSERT INTO feature_stats(feature,document_frequency) "
                "SELECT feature,COUNT(*) FROM memory_features GROUP BY feature"
            )

    def tearDown(self) -> None:
        self.store.close()
        self.tmp.cleanup()

    def test_a_dry_run_reports_the_template_and_writes_nothing(self) -> None:
        planned = refeature.plan(self.store)
        self.assertEqual(planned["memories_changed"], 1)
        self.assertIn("tok:vault", features(self.store, self.ids[0]))

    def test_applying_removes_the_template_from_the_index(self) -> None:
        refeature.run(self.store, apply=True)
        stored = features(self.store, self.ids[0])
        self.assertNotIn("tok:vault", stored)
        self.assertIn("tok:router", stored)

    def test_content_is_not_rewritten(self) -> None:
        before = self.store.get_memory(self.ids[0])["content"]
        refeature.run(self.store, apply=True)
        self.assertEqual(self.store.get_memory(self.ids[0])["content"], before)

    def test_it_is_idempotent(self) -> None:
        refeature.run(self.store, apply=True)
        self.assertEqual(refeature.verify(self.store)["memories_changed"], 0)
        self.assertTrue(refeature.verify(self.store)["clean"])

    def test_document_frequency_follows_the_new_rows(self) -> None:
        refeature.run(self.store, apply=True)
        row = self.store._conn.execute(
            "SELECT document_frequency FROM feature_stats WHERE feature='tok:vault'"
        ).fetchone()
        self.assertIsNone(row)

    def test_a_manifest_records_what_it_did(self) -> None:
        manifest = self.root / "manifests" / "refeature.json"
        refeature.run(self.store, apply=True, manifest_path=manifest)
        written = json.loads(manifest.read_text())
        self.assertTrue(written["applied"])
        self.assertEqual(written["memories_changed"], 1)
        self.assertEqual(written["feature_rows_after"], written["feature_rows_after"])
        self.assertIn("top_removed", written)


if __name__ == "__main__":
    unittest.main()
