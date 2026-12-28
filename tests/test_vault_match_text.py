"""Retrieval scores the note, not the importer's template (#236).

Measured 2026-12-12 on the live store: of 961 active memories retrieved in 30 days,
611 were vault imports and 441 of those (72%) were never credited, against 106 of 350
(30%) for everything else. `_score()` tokenized ``memory["content"]`` verbatim, so
``Vault note:``, ``Path: <file>.md`` and ``Section:`` were part of every Jaccard
intersection and union, and a query containing those words phrase-matched thousands
of notes at once.

The fix is read-time: score and phrase-match on the note with the deterministic
scaffolding removed, leaving the title, heading and body - and leaving stored
content untouched, so there is nothing to migrate and nothing to undo.
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tests._bootstrap import ROOT  # noqa: F401  (loads the package as ``cortex``)

from cortex.retrieval import MemoryRetriever, _content_token_set, match_text
from cortex.store import CortexStore

VAULT_NOTE = (
    "Vault note: AdGuard Home Path: homelab/AdGuard Home.md Section: AdGuard Home › Notes"
    " - Router DHCP DNS points clients to the Pi-hole."
)


class MatchTextTests(unittest.TestCase):
    def setUp(self) -> None:
        match_text.cache_clear()
        _content_token_set.cache_clear()

    def test_scaffolding_tokens_are_not_evidence(self) -> None:
        tokens = _content_token_set(match_text(VAULT_NOTE))
        for scaffolding in ("vault", "note", "path", "section", "md", "homelab", "adguard.md"):
            self.assertNotIn(scaffolding, tokens, scaffolding)

    def test_the_note_itself_survives(self) -> None:
        tokens = _content_token_set(match_text(VAULT_NOTE))
        for substance in ("adguard", "router", "dhcp", "dns", "clients", "pi-hole"):
            self.assertIn(substance, tokens, substance)

    def test_plain_content_is_untouched(self) -> None:
        plain = "The VPS hosts the Cortex brain and runs the nightly verify."
        self.assertEqual(match_text(plain), plain)

    def test_a_header_only_note_never_comes_back_blank(self) -> None:
        bare = "Vault note: Church Path: Church.md Section: Church"
        text = match_text(bare)
        self.assertTrue(text.strip())
        self.assertIn("Church", text)

    def test_the_scaffolding_phrase_no_longer_matches(self) -> None:
        self.assertNotIn("vault note", match_text(VAULT_NOTE).casefold())

    def test_it_is_memoised_per_body(self) -> None:
        self.assertIs(match_text(VAULT_NOTE), match_text(VAULT_NOTE))


class ScaffoldingQueryTests(unittest.TestCase):
    """A query made of scaffolding words must not be answered by the template."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = CortexStore(Path(self.tmp.name) / "cortex.db")

    def tearDown(self) -> None:
        self.store.close()
        self.tmp.cleanup()

    def test_a_template_only_query_does_not_surface_the_note(self) -> None:
        """The scaffolding words used to score as evidence; they must not any more.

        #236 stopped the read-time matcher crediting the template, which left the
        semantic half doing the work: the note still reached the top-3 of a
        scaffolding-only query through its stored features. Since #237 those features
        are built from ``match_text`` too, so the note has nothing left to be found
        by - and if a query ever does reach it, neither component the template was
        inflating may be credited.
        """
        vault_id, _ = self.store.add_memory(VAULT_NOTE, kind="semantic", confidence=0.9, importance=0.6)
        results = MemoryRetriever(self.store, threshold=0.0).search(
            "vault note path section", limit=3
        )
        self.assertNotIn(vault_id, {result.memory["id"] for result in results})
        for scored in results:
            self.assertEqual(scored.components["phrase"], 0.0)
            self.assertLess(scored.components["lexical"], 0.05)

    def test_the_body_still_answers_a_real_question(self) -> None:
        vault_id, _ = self.store.add_memory(VAULT_NOTE, kind="semantic", confidence=0.9, importance=0.6)
        results = MemoryRetriever(self.store, threshold=0.10).search(
            "where does DHCP send DNS clients", limit=3
        )
        self.assertIn(vault_id, {result.memory["id"] for result in results})


if __name__ == "__main__":
    unittest.main()
