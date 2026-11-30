"""ROWID watermarks that make re-importing a snapshot a no-op."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Mapping

WATERMARK_DDL = """
CREATE TABLE IF NOT EXISTS ingest_watermarks (
    source     TEXT PRIMARY KEY,
    last_rowid INTEGER NOT NULL DEFAULT 0,
    last_date  INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
)
"""


def ensure_watermarks(conn: sqlite3.Connection) -> None:
    conn.execute(WATERMARK_DDL)
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_ingest_watermarks_updated ON ingest_watermarks(updated_at)"
    )


def read_watermarks_conn(conn: sqlite3.Connection) -> dict[str, dict[str, int]]:
    try:
        rows = conn.execute(
            "SELECT source, last_rowid, last_date FROM ingest_watermarks"
        ).fetchall()
    except sqlite3.Error:
        return {}
    return {
        str(row[0]): {"last_rowid": int(row[1] or 0), "last_date": int(row[2] or 0)}
        for row in rows
    }


def read_watermarks(db_path: str | Path) -> dict[str, dict[str, int]]:
    """Read watermarks without creating or migrating the database."""

    path = Path(db_path).expanduser()
    if not path.exists():
        return {}
    try:
        # ``immutable`` keeps a preview run from creating -wal/-shm sidecars,
        # so a dry-run is byte-for-byte invisible even next to a live staging
        # database.  The staging DB is quiescent while previewing.
        conn = sqlite3.connect(f"file:{path}?mode=ro&immutable=1", uri=True, timeout=5.0)
    except sqlite3.Error:
        return {}
    try:
        return read_watermarks_conn(conn)
    finally:
        conn.close()


def write_watermark(
    conn: sqlite3.Connection,
    source: str,
    *,
    last_rowid: int,
    last_date: int | str | None = None,
) -> None:
    date_value = 0
    if isinstance(last_date, str) and last_date:
        try:
            date_value = int(datetime.fromisoformat(last_date).timestamp())
        except ValueError:
            date_value = 0
    elif isinstance(last_date, (int, float)) and last_date:
        date_value = int(last_date)
    conn.execute(
        """INSERT INTO ingest_watermarks(source, last_rowid, last_date, updated_at)
           VALUES(?,?,?,?)
           ON CONFLICT(source) DO UPDATE SET
             last_rowid=excluded.last_rowid,
             last_date=excluded.last_date,
             updated_at=excluded.updated_at""",
        (source, int(last_rowid), date_value, datetime.now(timezone.utc).isoformat()),
    )
