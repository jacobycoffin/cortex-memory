"""Read-only readers for each database in a macOS export snapshot.

Every connection is opened ``mode=ro`` with ``PRAGMA query_only=ON``.  A source
that is absent from the snapshot is reported as skipped, never faked.
"""

from __future__ import annotations

import gzip
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence

from .attributed_body import decode_attributed_body
from .extract import apple_timestamp_to_iso

MESSAGES_DB = "messages.db"
NOTES_DB = "notes.db"
SAFARI_DB = "safari_history.db"
MAIL_DB = "mail_envelope_V10.db"
CONTACTS_DB = "contacts.db"
REMINDERS_GLOB = "reminders_store*.db"


def connect_readonly(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only=ON")
    return conn


@dataclass
class RawMessage:
    rowid: int
    guid: str
    text: str
    observed_at: str
    from_me: bool
    handle: str
    chat_rowid: int | None
    chat_guid: str | None
    chat_name: str | None
    chat_handles: list[str] = field(default_factory=list)
    had_text: bool = True


@dataclass
class RawNote:
    pk: int
    title: str
    summary: str
    modified_at: str
    body: str = ""


@dataclass
class RawReminder:
    pk: int
    title: str
    notes: str
    due_at: str
    completed: bool


# --- messages ---------------------------------------------------------------

_MESSAGE_SQL = """
SELECT m.ROWID      AS rowid,
       m.guid       AS guid,
       m.text       AS text,
       m.attributedBody AS attributed_body,
       m.date       AS date,
       m.is_from_me AS is_from_me,
       h.id         AS handle,
       cmj.chat_id  AS chat_rowid,
       c.guid       AS chat_guid,
       c.display_name AS chat_name
  FROM message m
  LEFT JOIN handle h ON h.ROWID = m.handle_id
  LEFT JOIN chat_message_join cmj ON cmj.message_id = m.ROWID
  LEFT JOIN chat c ON c.ROWID = cmj.chat_id
 WHERE m.ROWID > ?
 ORDER BY m.ROWID
 LIMIT ?
"""


def _chat_handles(conn: sqlite3.Connection, chat_ids: Sequence[int]) -> dict[int, list[str]]:
    if not chat_ids:
        return {}
    placeholders = ",".join("?" for _ in chat_ids)
    try:
        rows = conn.execute(
            f"""SELECT chj.chat_id AS chat_id, h.id AS handle
                  FROM chat_handle_join chj JOIN handle h ON h.ROWID = chj.handle_id
                 WHERE chj.chat_id IN ({placeholders})""",
            tuple(chat_ids),
        ).fetchall()
    except sqlite3.Error:
        return {}
    result: dict[int, list[str]] = {}
    for row in rows:
        result.setdefault(int(row["chat_id"]), []).append(str(row["handle"] or ""))
    return result


def iter_messages(
    path: Path, *, after_rowid: int, limit: int
) -> tuple[list[RawMessage], int, str]:
    """Return ``(messages, max_rowid, max_date)`` for rows above the watermark."""

    if not path.exists():
        return [], after_rowid, ""
    conn = connect_readonly(path)
    try:
        rows = conn.execute(_MESSAGE_SQL, (after_rowid, limit)).fetchall()
        handles_by_chat = _chat_handles(
            conn, sorted({int(row["chat_rowid"]) for row in rows if row["chat_rowid"] is not None})
        )
    finally:
        conn.close()

    messages: list[RawMessage] = []
    seen: set[int] = set()
    max_rowid = after_rowid
    max_date = ""
    for row in rows:
        rowid = int(row["rowid"])
        max_rowid = max(max_rowid, rowid)
        if rowid in seen:  # one row can join several chats
            continue
        seen.add(rowid)
        text = (row["text"] or "").strip()
        had_text = bool(text)
        if not text:
            text = decode_attributed_body(row["attributed_body"]) or ""
        observed_at = apple_timestamp_to_iso(row["date"])
        max_date = max(max_date, observed_at)
        chat_rowid = int(row["chat_rowid"]) if row["chat_rowid"] is not None else None
        messages.append(
            RawMessage(
                rowid=rowid,
                guid=str(row["guid"] or ""),
                text=text,
                observed_at=observed_at,
                from_me=bool(row["is_from_me"]),
                handle=str(row["handle"] or ""),
                chat_rowid=chat_rowid,
                chat_guid=str(row["chat_guid"]) if row["chat_guid"] else None,
                chat_name=str(row["chat_name"]) if row["chat_name"] else None,
                chat_handles=handles_by_chat.get(chat_rowid, []) if chat_rowid is not None else [],
                had_text=had_text,
            )
        )
    return messages, max_rowid, max_date


def count_messages(path: Path) -> int:
    if not path.exists():
        return 0
    conn = connect_readonly(path)
    try:
        return int(conn.execute("SELECT COUNT(*) FROM message").fetchone()[0])
    finally:
        conn.close()


# --- notes ------------------------------------------------------------------


def _decode_note_body(blob: bytes | None) -> str:
    """Notes store their body gzipped; best-effort plain-text recovery."""

    if not blob:
        return ""
    try:
        raw = gzip.decompress(blob)
    except (OSError, EOFError):
        return ""
    # The body is a protobuf; readable runs are UTF-8 fragments between control
    # bytes. Keep runs long enough to be prose, never guesses.
    chunks: list[str] = []
    current: list[str] = []
    for byte in raw:
        if 32 <= byte <= 126 or byte in (9, 10, 13):
            current.append(chr(byte))
        else:
            if len(current) >= 12:
                chunks.append("".join(current))
            current = []
    if len(current) >= 12:
        chunks.append("".join(current))
    return " ".join(chunk.strip() for chunk in chunks if chunk.strip())[:4000]


def iter_notes(path: Path, *, after_pk: int, limit: int) -> tuple[list[RawNote], int, str]:
    if not path.exists():
        return [], after_pk, ""
    conn = connect_readonly(path)
    try:
        columns = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(ZICCLOUDSYNCINGOBJECT)").fetchall()
        }
        content_column = "ZCONTENT" if "ZCONTENT" in columns else None
        summary_column = "ZSUMMARY" if "ZSUMMARY" in columns else None
        date_column = "ZMODIFICATIONDATE" if "ZMODIFICATIONDATE" in columns else "ZCREATIONDATE"
        select = [
            "o.Z_PK AS pk",
            "COALESCE(o.ZTITLE1, o.ZUSERTITLE, o.ZTITLE, '') AS title",
            f"COALESCE(o.{summary_column}, '') AS summary" if summary_column else "'' AS summary",
            f"o.{date_column} AS modified" if date_column in columns else "0 AS modified",
            f"o.{content_column} AS content" if content_column else "'' AS content",
        ]
        rows = conn.execute(
            f"""SELECT {', '.join(select)}
                  FROM ZICCLOUDSYNCINGOBJECT o
                 WHERE o.Z_PK > ?
                 ORDER BY o.Z_PK LIMIT ?""",
            (after_pk, limit),
        ).fetchall()
        body_column = "ZDATA" if "ZICNOTEDATA" in {
            row["name"] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        } else None
        bodies: dict[int, bytes] = {}
        if body_column:
            ids = [int(row["pk"]) for row in rows]
            if ids:
                placeholders = ",".join("?" for _ in ids)
                for body_row in conn.execute(
                    f"SELECT ZNOTE AS note, ZDATA AS data FROM ZICNOTEDATA WHERE ZNOTE IN ({placeholders})",
                    tuple(ids),
                ).fetchall():
                    if body_row["data"]:
                        bodies[int(body_row["note"])] = bytes(body_row["data"])
    except sqlite3.Error:
        return [], after_pk, ""
    finally:
        conn.close()

    notes: list[RawNote] = []
    max_pk = after_pk
    max_date = ""
    for row in rows:
        pk = int(row["pk"])
        max_pk = max(max_pk, pk)
        title = str(row["title"] or "").strip()
        summary = str(row["summary"] or "").strip()
        body = str(row["content"] or "").strip() or _decode_note_body(bodies.get(pk))
        modified_at = apple_timestamp_to_iso(row["modified"])
        max_date = max(max_date, modified_at)
        if not (title or summary or body):
            continue
        notes.append(RawNote(pk=pk, title=title, summary=summary, modified_at=modified_at, body=body))
    return notes, max_pk, max_date


# --- reminders --------------------------------------------------------------


def iter_reminders(path: Path, *, after_pk: int, limit: int) -> tuple[list[RawReminder], int, str]:
    if not path.exists():
        return [], after_pk, ""
    conn = connect_readonly(path)
    try:
        rows = conn.execute(
            """SELECT Z_PK AS pk, ZTITLE AS title, ZNOTES AS notes, ZDUEDATE AS due,
                      COALESCE(ZCOMPLETED, 0) AS completed
                 FROM ZREMCDREMINDER WHERE Z_PK > ? ORDER BY Z_PK LIMIT ?""",
            (after_pk, limit),
        ).fetchall()
    except sqlite3.Error:
        return [], after_pk, ""
    finally:
        conn.close()
    reminders: list[RawReminder] = []
    max_pk = after_pk
    max_date = ""
    for row in rows:
        pk = int(row["pk"])
        max_pk = max(max_pk, pk)
        due_at = apple_timestamp_to_iso(row["due"])
        max_date = max(max_date, due_at)
        title = str(row["title"] or "").strip()
        if not title:
            continue
        reminders.append(
            RawReminder(
                pk=pk,
                title=title,
                notes=str(row["notes"] or "").strip(),
                due_at=due_at,
                completed=bool(row["completed"]),
            )
        )
    return reminders, max_pk, max_date


# --- low-signal counters ----------------------------------------------------


def iter_safari_visits(path: Path, *, after_pk: int, limit: int) -> tuple[list[sqlite3.Row], int]:
    if not path.exists():
        return [], after_pk
    conn = connect_readonly(path)
    try:
        rows = conn.execute(
            """SELECT v.id AS id, i.url AS url, v.visit_time AS visit_time
                 FROM history_visits v JOIN history_items i ON i.id = v.history_item
                WHERE v.id > ? ORDER BY v.id LIMIT ?""",
            (after_pk, limit),
        ).fetchall()
    except sqlite3.Error:
        return [], after_pk
    finally:
        conn.close()
    max_pk = after_pk
    for row in rows:
        max_pk = max(max_pk, int(row["id"]))
    return rows, max_pk


def safari_rowid_bounds(path: Path) -> tuple[int, int]:
    if not path.exists():
        return 0, 0
    conn = connect_readonly(path)
    try:
        row = conn.execute("SELECT COUNT(*) AS n, COALESCE(MAX(id), 0) AS m FROM history_visits").fetchone()
        return int(row["n"]), int(row["m"])
    finally:
        conn.close()


def iter_mail(path: Path, *, after_pk: int, limit: int) -> tuple[list[sqlite3.Row], int]:
    if not path.exists():
        return [], after_pk
    conn = connect_readonly(path)
    try:
        rows = conn.execute(
            """SELECT ROWID AS rowid, subject AS subject, date_received AS received
                 FROM messages WHERE ROWID > ? ORDER BY ROWID LIMIT ?""",
            (after_pk, limit),
        ).fetchall()
    except sqlite3.Error:
        return [], after_pk
    finally:
        conn.close()
    max_rowid = after_pk
    for row in rows:
        max_rowid = max(max_rowid, int(row["rowid"]))
    return rows, max_rowid
