"""The app collector: symlink farm, watermark, staged proposals, honest failures."""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import sys
import tempfile
import time
import unittest
from pathlib import Path

from tests._bootstrap import ROOT  # noqa: F401

sys.path.insert(0, str(ROOT / "app-macos"))
import collector  # noqa: E402


def _apple_ns(seconds_ago: float) -> int:
    return int((time.time() - 978307200 - seconds_ago) * 1_000_000_000)


def _make_chat_db(path: Path, *, messages: int = 12) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    try:
        con.executescript(
            """
            CREATE TABLE handle(ROWID INTEGER PRIMARY KEY, id TEXT);
            CREATE TABLE chat(ROWID INTEGER PRIMARY KEY, guid TEXT, display_name TEXT);
            CREATE TABLE message(
              ROWID INTEGER PRIMARY KEY, guid TEXT, text TEXT, attributedBody BLOB,
              date INTEGER, is_from_me INTEGER, handle_id INTEGER
            );
            CREATE TABLE chat_message_join(chat_id INTEGER, message_id INTEGER);
            CREATE TABLE chat_handle_join(chat_id INTEGER, handle_id INTEGER);
            """
        )
        con.execute("INSERT INTO handle(ROWID,id) VALUES(1,'friend@example.invalid')")
        con.execute("INSERT INTO chat(ROWID,guid,display_name) VALUES(1,'chat-1','Fictional Friend')")
        con.execute("INSERT INTO chat_handle_join(chat_id,handle_id) VALUES(1,1)")
        texts = [
            "I prefer oat milk in my coffee.",
            "My birthday is March 3.",
            "I need to schedule the dentist appointment on Friday.",
            "The weather has been strange this week.",
            "I love the blue notebook on the shelf.",
            "I need to renew the car registration next month.",
            "We moved to a fictional apartment near the park.",
            "I always buy the same brand of tea.",
            "The meeting is at the library on Tuesday.",
            "I have a doctor appointment on Monday.",
            "I prefer the window seat on trains.",
            "My favourite colour is violet.",
        ]
        for index in range(max(messages, len(texts))):
            text = texts[index % len(texts)] if index < len(texts) else f"Chatter message {index}."
            con.execute(
                "INSERT INTO message(ROWID,guid,text,attributedBody,date,is_from_me,handle_id)"
                " VALUES(?,?,?,NULL,?,?,1)",
                (index + 1, f"guid-{index + 1}", text, _apple_ns(3600 + index * 60), index % 2),
            )
            con.execute("INSERT INTO chat_message_join(chat_id,message_id) VALUES(1,?)", (index + 1,))
        con.commit()
    finally:
        con.close()


class CollectorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="cortex-collector-"))
        self.home = self.tmp / "home"
        self.chat = self.home / "Library" / "Messages" / "chat.db"
        _make_chat_db(self.chat)
        self.original_home = collector.HOME
        collector.HOME = self.home
        collector.configure(
            state_path=self.tmp / "state.json",
            staging_db=self.tmp / "staging.db",
            source_root=self.tmp / "sources",
            port=8799,
        )
        collector._STATE = None  # noqa: SLF001 - test isolation
        collector._LAST_FINGERPRINT = None  # noqa: SLF001
        collector._STOP.clear()  # noqa: SLF001

    def tearDown(self) -> None:
        collector.HOME = self.original_home
        collector._STATE = None  # noqa: SLF001
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_first_run_stages_proposals_and_second_run_is_a_noop(self) -> None:
        self.assertTrue(collector.run_once(force=True))
        state = json.loads((self.tmp / "state.json").read_text())
        messages = state["sources"]["messages"]
        self.assertEqual(messages["status"], "ok")
        self.assertGreater(messages["rows_seen"], 0)
        self.assertGreater(state["staged_total"], 0)
        self.assertGreater(state["backfill"]["current_rowid"], 0)
        self.assertTrue((self.tmp / "sources" / "messages.db").is_symlink())

        con = sqlite3.connect(self.tmp / "staging.db")
        try:
            proposals = con.execute("SELECT COUNT(*) FROM memory_creation_proposals").fetchone()[0]
            watermark = con.execute(
                "SELECT last_rowid FROM ingest_watermarks WHERE source='messages'"
            ).fetchone()[0]
        finally:
            con.close()
        self.assertGreater(proposals, 0)
        self.assertGreater(watermark, 0)

        self.assertTrue(collector.run_once(force=True))
        state = json.loads((self.tmp / "state.json").read_text())
        self.assertEqual(state["sources"]["messages"]["rows_seen"], 0)
        self.assertEqual(state["sources"]["messages"]["proposals"], 0)
        self.assertEqual(state["staged_total"], proposals)

    def test_status_marks_missing_sources_stale(self) -> None:
        collector.run_once(force=True)
        status = collector.status()
        labels = {item["label"] for item in status["sources"]}
        self.assertIn("IMESSAGE", labels)
        self.assertIn("MAIL", labels)
        mail = next(item for item in status["sources"] if item["label"] == "MAIL")
        self.assertTrue(mail["stale"])
        self.assertIn(mail["status"], {"missing", "error", "blocked"})

    def test_permission_failure_is_blocked_not_silent(self) -> None:
        if os.geteuid() == 0:
            self.skipTest("root can read a chmod-000 database")
        os.chmod(self.chat, 0o000)
        try:
            collector.run_once(force=True)
            state = json.loads((self.tmp / "state.json").read_text())
        finally:
            os.chmod(self.chat, 0o600)
        self.assertTrue(state["blocked"])
        self.assertIn("Full Disk Access", state["last_error"])
        messages = state["sources"]["messages"]
        self.assertEqual(messages["status"], "blocked")
        self.assertIn("unable to open database file", messages["error"])


if __name__ == "__main__":
    unittest.main()
