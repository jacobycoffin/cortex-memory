"""macOS export ingester: watermark, provenance, precision, dry-run safety."""

from __future__ import annotations

import hashlib
import sqlite3
import tempfile
import unittest
from pathlib import Path

from tests._bootstrap import ROOT  # noqa: F401  (loads the package as ``cortex``)

from cortex.macos_ingest import EntityResolver, IngestRunner
from cortex.macos_ingest.attributed_body import decode_attributed_body
from cortex.store import CortexStore

APPLE_EPOCH = 978307200
DAY = 86400


def typedstream(text: str) -> bytes:
    """Minimal typedstream blob shaped like a real iMessage attributedBody."""

    payload = text.encode("utf-8")
    assert len(payload) < 128
    return (
        b"\x04\x0bstreamtyped\x81\xe8\x03\x84\x01@\x84\x84\x84\x12NSAttributedString\x00"
        b"\x84\x84\x08NSObject\x00\x85\x92\x84\x84\x84\x08NSString\x01\x94\x84\x01+"
        + bytes([len(payload)])
        + payload
        + b"\x86\x84\x02iI\x01\x0c"
    )


def build_messages_db(path: Path) -> None:
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE handle (ROWID INTEGER PRIMARY KEY, id TEXT, service TEXT);
        CREATE TABLE chat (
            ROWID INTEGER PRIMARY KEY, guid TEXT, display_name TEXT, chat_identifier TEXT
        );
        CREATE TABLE message (
            ROWID INTEGER PRIMARY KEY, guid TEXT, text TEXT, attributedBody BLOB,
            date INTEGER, is_from_me INTEGER, handle_id INTEGER,
            cache_has_attachments INTEGER, associated_message_type INTEGER
        );
        CREATE TABLE chat_message_join (chat_id INTEGER, message_id INTEGER);
        CREATE TABLE chat_handle_join (chat_id INTEGER, handle_id INTEGER);
        """
    )
    conn.execute("INSERT INTO handle VALUES (1,'+15551230000','iMessage')")
    conn.execute("INSERT INTO handle VALUES (2,'+15559876543','iMessage')")
    conn.execute(
        "INSERT INTO chat VALUES (10,'iMessage;-;+15551230000','Mom','+15551230000')"
    )
    conn.execute("INSERT INTO chat_handle_join VALUES (10,1)")
    base = 800_000_000  # seconds since the Apple epoch
    rows = [
        (
            1,
            "GUID-COMMIT-1",
            "I'll pick up the blue Nike shoes size 10 tomorrow at 5pm",
            None,
            base,
            1,
            1,
        ),
        (2, "GUID-CHATTER-1", "lol yeah", None, base + 60, 0, 1),
        (
            3,
            "GUID-BLOB-1",
            None,
            typedstream("My birthday is March 3"),
            base + 120,
            0,
            2,
        ),
        (4, "GUID-FACT-1", "I live in Austin", None, base + 180, 0, 1),
        (5, "GUID-OK-1", "ok", None, base + 240, 1, 1),
    ]
    conn.executemany("INSERT INTO message VALUES (?,?,?,?,?,?,?,0,0)", rows)
    conn.executemany(
        "INSERT INTO chat_message_join VALUES (10,?)",
        [(1,), (2,), (4,), (5,)],
    )
    conn.commit()
    conn.close()


def build_contacts_db(path: Path) -> None:
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE ZABCDRECORD (
            Z_PK INTEGER PRIMARY KEY, ZFIRSTNAME TEXT, ZLASTNAME TEXT,
            ZNICKNAME TEXT, ZORGANIZATION TEXT, ZME INTEGER
        );
        CREATE TABLE ZABCDPHONENUMBER (Z_PK INTEGER PRIMARY KEY, ZOWNER INTEGER, ZFULLNUMBER TEXT);
        CREATE TABLE ZABCDEMAILADDRESS (Z_PK INTEGER PRIMARY KEY, ZOWNER INTEGER, ZADDRESS TEXT);
        CREATE TABLE ZABCDMESSAGINGADDRESS (Z_PK INTEGER PRIMARY KEY, ZOWNER INTEGER, ZADDRESS TEXT);
        """
    )
    conn.execute("INSERT INTO ZABCDRECORD VALUES (1,'Jacoby','Coffin',NULL,NULL,1)")
    conn.execute("INSERT INTO ZABCDRECORD VALUES (2,'Jane','Doe',NULL,NULL,0)")
    conn.execute("INSERT INTO ZABCDPHONENUMBER VALUES (1,2,'+1 (555) 123-0000')")
    conn.commit()
    conn.close()


def db_fingerprint(path: Path) -> str:
    digest = hashlib.sha256()
    for suffix in ("", "-wal", "-shm"):
        candidate = Path(str(path) + suffix)
        if candidate.exists():
            digest.update(suffix.encode())
            digest.update(candidate.read_bytes())
    return digest.hexdigest()


class MacosIngestTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.snapshot = self.root / "snapshot"
        self.snapshot.mkdir()
        build_messages_db(self.snapshot / "messages.db")
        build_contacts_db(self.snapshot / "contacts.db")
        self.db = self.root / "staging.db"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_ingest(self, *, apply: bool = True, limit: int | None = None, db: Path | None = None):
        runner = IngestRunner(
            self.snapshot,
            db_path=db or self.db,
            apply=apply,
            limit=limit,
            batch_size=50,
        )
        with runner as ingest:
            return ingest.run()

    def proposals(self) -> list[dict]:
        store = CortexStore(self.db)
        try:
            return store.list_memory_creation_proposals(status="pending")
        finally:
            store.close()

    # -- extraction and provenance ---------------------------------------
    def test_commitment_becomes_a_fact_with_its_guid(self) -> None:
        self.run_ingest()
        proposals = self.proposals()
        commitment = next(p for p in proposals if "Nike" in p["content"])
        self.assertIn("committed on", commitment["content"])
        self.assertIn("size 10", commitment["content"])
        self.assertEqual(commitment["source_type"], "imessage")
        self.assertEqual(commitment["source_category"], "USER_STATED")
        self.assertIn("GUID-COMMIT-1", commitment["candidate"]["evidence_ids"])
        self.assertEqual(commitment["status"], "pending")
        self.assertTrue(commitment["candidate"]["observed_at"].startswith("2026-"))

    def test_attributed_body_only_rows_are_not_dropped(self) -> None:
        self.run_ingest()
        proposals = self.proposals()
        birthday = next(p for p in proposals if "birthday" in p["content"].lower())
        self.assertIn("March 3", birthday["content"])
        self.assertIn("GUID-BLOB-1", birthday["candidate"]["evidence_ids"])

    def test_unrelated_messages_produce_nothing(self) -> None:
        stats = self.run_ingest()
        messages = next(stat for stat in stats if stat.source == "messages")
        self.assertGreater(messages.rows_new, messages.extracted)
        contents = [p["content"].casefold() for p in self.proposals()]
        self.assertFalse(any("lol" in content for content in contents))
        self.assertFalse(any(content.startswith("ok") for content in contents))
        self.assertEqual(len(contents), 3)

    # -- entities ---------------------------------------------------------
    def test_contacts_resolution_maps_a_number_to_a_name(self) -> None:
        resolver = EntityResolver.from_snapshot(self.snapshot)
        entity = resolver.resolve_handle("+15551230000")
        self.assertEqual(entity.display_name, "Jane Doe")
        self.assertEqual(entity.entity_id, "person:jane-doe")
        unknown = resolver.resolve_handle("+15550001111")
        self.assertEqual(unknown.entity_id, "handle:15550001111")
        self.assertEqual(unknown.kind, "handle")

    def test_mom_resolves_to_a_stable_entity_id(self) -> None:
        self.run_ingest()
        proposals = self.proposals()
        mom_items = [p for p in proposals if "Mom" in p["content"]]
        self.assertTrue(mom_items)
        for proposal in mom_items:
            self.assertIn("person:mom", proposal["candidate"]["entities"])

    # -- watermarks -------------------------------------------------------
    def test_second_run_imports_zero_new_items(self) -> None:
        first = self.run_ingest()
        count_after_first = len(self.proposals())
        second = self.run_ingest()
        messages = next(stat for stat in second if stat.source == "messages")
        self.assertEqual(messages.rows_new, 0)
        self.assertEqual(messages.extracted, 0)
        self.assertEqual(messages.proposals, 0)
        self.assertEqual(len(self.proposals()), count_after_first)
        self.assertGreater(next(s for s in first if s.source == "messages").rows_new, 0)

    # -- dry run ----------------------------------------------------------
    def test_dry_run_writes_nothing(self) -> None:
        self.run_ingest()  # create the staging db and rows
        before = db_fingerprint(self.db)
        stats = self.run_ingest(apply=False)
        self.assertEqual(db_fingerprint(self.db), before)
        messages = next(stat for stat in stats if stat.source == "messages")
        self.assertEqual(messages.rows_new, 0)  # watermark is honoured

    def test_dry_run_reports_extraction_without_a_database(self) -> None:
        target = self.root / "never-created.db"
        stats = self.run_ingest(apply=False, db=target)
        self.assertFalse(target.exists())
        self.assertGreater(next(s for s in stats if s.source == "messages").extracted, 0)

    def test_limit_caps_scanned_rows(self) -> None:
        stats = self.run_ingest(limit=2)
        messages = next(stat for stat in stats if stat.source == "messages")
        self.assertEqual(messages.rows_seen, 2)


class AttributedBodyTestCase(unittest.TestCase):
    def test_decodes_a_typedstream_blob(self) -> None:
        self.assertEqual(decode_attributed_body(typedstream("hello there")), "hello there")

    def test_garbage_returns_none(self) -> None:
        self.assertIsNone(decode_attributed_body(b"\x00\x01\x02"))
        self.assertIsNone(decode_attributed_body(None))


if __name__ == "__main__":
    unittest.main()
