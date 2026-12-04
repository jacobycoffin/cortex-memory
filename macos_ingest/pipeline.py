"""Orchestration: watermark → extract → resolve entities → stage proposals.

The runner is deliberately conservative:

* dry-run opens no store and writes nothing;
* apply writes only ``ingest_watermarks`` and ``memory_creation_proposals`` in
  the staging database, through ``CortexStore.propose_memory_creation``;
* the live Cortex database path is refused outright.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable

from .entities import EntityResolver
from .extract import ExtractedItem, MessageInput, extract_messages, make_item_from_sentence
from .sources import (
    MAIL_DB,
    MESSAGES_DB,
    NOTES_DB,
    REMINDERS_GLOB,
    SAFARI_DB,
    iter_mail,
    iter_messages,
    iter_notes,
    iter_reminders,
    iter_safari_visits,
)

from .watermark import ensure_watermarks, read_watermarks, write_watermark

DEFAULT_DB_NAME = "cortex-staging.db"


@dataclass
class SourceStats:
    source: str
    rows_seen: int = 0
    rows_new: int = 0
    extracted: int = 0
    proposals: int = 0
    skipped: int = 0
    note: str = ""
    errors: list[str] = field(default_factory=list)

    def as_row(self) -> tuple[str, int, int, int, int, int, str]:
        return (
            self.source,
            self.rows_seen,
            self.rows_new,
            self.extracted,
            self.proposals,
            self.skipped,
            self.note or ("; ".join(self.errors) if self.errors else ""),
        )


def _live_brain_paths() -> set[Path]:
    candidates = {
        Path.home() / ".hermes" / "cortex" / "cortex.db",
        Path(os.environ.get("CORTEX_DB_PATH", "")) if os.environ.get("CORTEX_DB_PATH") else None,
    }
    return {path.resolve() for path in candidates if path is not None}


def _is_live_brain(path: Path) -> bool:
    resolved = path.expanduser().resolve()
    return resolved in _live_brain_paths()


class IngestRunner:
    def __init__(
        self,
        snapshot_dir: str | Path,
        *,
        db_path: str | Path | None = None,
        apply: bool = False,
        limit: int | None = None,
        batch_size: int = 2000,
        llm: bool = False,
        progress: Callable[[str, dict[str, Any]], None] | None = None,
    ) -> None:
        self.snapshot = Path(snapshot_dir).expanduser()
        self.db_path = Path(db_path).expanduser() if db_path else self.snapshot.parent / DEFAULT_DB_NAME
        self.apply = bool(apply)
        self.limit = limit
        self.batch_size = max(1, int(batch_size))
        self.llm = bool(llm)
        self.progress = progress
        self.resolver = EntityResolver.from_snapshot(self.snapshot)
        self.stats: list[SourceStats] = []
        self._store = None
        self._watermarks: dict[str, dict[str, int]] = {}
        self._seen: set[tuple[str, str]] = set()

    # -- lifecycle --------------------------------------------------------
    def __enter__(self) -> "IngestRunner":
        if self.apply:
            if _is_live_brain(self.db_path):
                raise RuntimeError(
                    "refusing to write the live Cortex database; "
                    "pass a staging --db path"
                )
            from ..store import CortexStore

            self._store = CortexStore(self.db_path)
            with self._store.transaction() as conn:
                ensure_watermarks(conn)
        self._watermarks = read_watermarks(self.db_path)
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._store is not None:
            self._store.close()
            self._store = None

    # -- public -----------------------------------------------------------
    def run(self) -> list[SourceStats]:
        """Run every source, recording a failure per source instead of aborting.

        The app collector runs unattended. One unreadable database (usually a
        missing Full Disk Access grant) must not stop the other sources, and the
        panel must be able to say which one failed.
        """
        self.stats = []
        runners = (
            ("messages", self._run_messages),
            ("notes", self._run_notes),
            ("reminders", self._run_reminders),
            (
                "safari_history",
                lambda: self._run_counted_only(
                    "safari_history", self.snapshot / SAFARI_DB, iter_safari_visits
                ),
            ),
            (
                "mail",
                lambda: self._run_counted_only(
                    "mail", self.snapshot / MAIL_DB, iter_mail
                ),
            ),
        )
        for source, runner in runners:
            try:
                self.stats.append(runner())
            except Exception as exc:  # noqa: BLE001 - report, never abort the collector
                self.stats.append(
                    SourceStats(
                        source=source,
                        note="source failed",
                        errors=[f"{type(exc).__name__}: {str(exc)[:300]}"],
                    )
                )
        return self.stats

    def _emit(self, source: str, stats: SourceStats, **extra: Any) -> None:
        if self.progress is None:
            return
        payload = {
            "rows_seen": stats.rows_seen,
            "rows_new": stats.rows_new,
            "extracted": stats.extracted,
            "proposals": stats.proposals,
            "skipped": stats.skipped,
        }
        payload.update(extra)
        try:
            self.progress(source, payload)
        except Exception:  # noqa: BLE001 - a status write must not stop ingestion
            pass

    # -- messages ---------------------------------------------------------
    def _run_messages(self) -> SourceStats:
        stats = SourceStats(source="messages")
        path = self.snapshot / MESSAGES_DB
        if not path.exists():
            stats.note = "missing snapshot file"
            return stats
        watermark = self._watermarks.get("messages", {}).get("last_rowid", 0)
        remaining = self.limit
        cursor = watermark
        max_date = ""
        while remaining is None or remaining > 0:
            batch_limit = self.batch_size if remaining is None else min(self.batch_size, remaining)
            if batch_limit <= 0:
                break
            messages, cursor_after, batch_date = iter_messages(
                path, after_rowid=cursor, limit=batch_limit
            )
            if not messages:
                break
            stats.rows_seen += len(messages)
            stats.rows_new += len(messages)
            max_date = max(max_date, batch_date)

            produced, duplicates = self._extract_conversations(messages)
            stats.extracted += len(produced)
            stats.skipped += max(0, len(messages) - len(produced) - duplicates)
            if self.apply and self._store is not None:
                created = self._stage_items(produced)
                stats.proposals += created
                with self._store.transaction() as conn:
                    write_watermark(conn, "messages", last_rowid=cursor_after, last_date=max_date)
            else:
                stats.proposals += len(produced)
            cursor = cursor_after
            if remaining is not None:
                remaining -= len(messages)
            self._emit("messages", stats, current_rowid=cursor_after)
        if self.llm:
            stats.note = "llm pass requested"
        return stats

    def _extract_conversations(self, messages: list) -> tuple[list[ExtractedItem], int]:
        groups: dict[str, list[MessageInput]] = {}
        for raw in messages:
            handles = raw.chat_handles or ([raw.handle] if raw.handle else [])
            conversation = self.resolver.resolve_conversation(raw.chat_name, raw.chat_guid, handles)
            speaker = self.resolver.speaker(from_me=raw.from_me, handle=raw.handle)
            speaker_name = speaker.display_name
            speaker_id = speaker.entity_id
            # A named one-to-one chat ("Mom") is the better name for the
            # counterpart than an unlabelled contact match.
            if (
                not raw.from_me
                and conversation.kind == "person"
                and conversation.display_name
                and conversation.display_name != speaker.display_name
            ):
                speaker_name = conversation.display_name
                speaker_id = conversation.entity_id
            key = conversation.entity_id
            groups.setdefault(key, []).append(
                MessageInput(
                    rowid=raw.rowid,
                    guid=raw.guid,
                    text=raw.text,
                    observed_at=raw.observed_at,
                    from_me=raw.from_me,
                    handle=raw.handle,
                    chat_guid=raw.chat_guid,
                    chat_name=raw.chat_name,
                    conversation_id=conversation.entity_id,
                    conversation_name=conversation.display_name,
                    speaker=speaker_name,
                    speaker_id=speaker_id,
                )
            )
        items: list[ExtractedItem] = []
        duplicates = 0
        for group in groups.values():
            extracted, dup = extract_messages(group)
            duplicates += dup
            if self.llm:
                extracted = extracted + self._llm_second_pass(group, extracted)
            for item in extracted:
                if item.dedupe_key in self._seen:
                    duplicates += 1
                    continue
                self._seen.add(item.dedupe_key)
                items.append(item)
        return items, duplicates

    def _llm_second_pass(
        self, group: list[MessageInput], already: list[ExtractedItem]
    ) -> list[ExtractedItem]:
        """Ask Jev about messages the heuristics skipped; never overrides them."""

        if getattr(self, "_classifier", None) is None:
            from .llm import LLMClassifier

            self._classifier = LLMClassifier()
        classifier = self._classifier
        if not classifier.available:
            return []
        covered = {guid for item in already for guid in item.message_guids}
        added: list[ExtractedItem] = []
        for message in group:
            if message.guid in covered or len(message.text.strip()) < 30:
                continue
            for sentence in classifier.sentences(message.text)[:3]:
                decision = classifier.classify(sentence)
                if decision is None:
                    if not classifier.available:
                        return added
                    continue
                added.append(
                    make_item_from_sentence(
                        message,
                        sentence,
                        category=decision.category,
                        confidence=decision.confidence,
                    )
                )
                break
        return added

    def _stage_items(self, items: Iterable[ExtractedItem]) -> int:
        if self._store is None:
            return 0
        created = 0
        for item in items:
            scope = {
                "source": "imessage",
                "conversation": item.conversation_id,
                "handle": item.conversation_handle,
                "observed_at": item.observed_at,
                "confidence": f"{item.confidence:.2f}",
            }
            if item.specifics:
                scope["specifics"] = ", ".join(item.specifics)
            self._store.propose_memory_creation(
                item.content,
                kind=item.kind,
                source_type="imessage",
                source_category="USER_STATED",
                source_ref=f"macos:imessage:{item.conversation_id}"[:500],
                context_mode="standalone",
                entities=[value for value in {item.conversation_id, item.speaker_id} if value],
                source_context=(
                    f"Imported from an iMessage export; conversation with {item.conversation_name}."
                )[:1000],
                observed_at=item.observed_at,
                confidence=item.confidence,
                importance=0.55 if item.category == "fact" else 0.65,
                volatility=0.25 if item.category == "commitment" else 0.45,
                scope=scope,
                evidence_ids=item.message_guids[:50],
                extraction_method="macos_heuristic",
                storage_policy="review_required",
            )
            created += 1
        return created

    # -- notes ------------------------------------------------------------
    def _run_notes(self) -> SourceStats:
        stats = SourceStats(source="notes")
        path = self.snapshot / NOTES_DB
        if not path.exists():
            stats.note = "missing snapshot file"
            return stats
        watermark = self._watermarks.get("notes", {}).get("last_rowid", 0)
        remaining = self.limit
        cursor = watermark
        max_date = ""
        while remaining is None or remaining > 0:
            batch_limit = self.batch_size if remaining is None else min(self.batch_size, remaining)
            notes, cursor_after, batch_date = iter_notes(path, after_pk=cursor, limit=batch_limit)
            if not notes:
                break
            max_date = max(max_date, batch_date)
            stats.rows_seen += len(notes)
            stats.rows_new += len(notes)
            items: list[ExtractedItem] = []
            for note in notes:
                body = (note.body or note.summary or "").strip()
                if len(body) < 80:
                    continue
                title = note.title or "Untitled note"
                content = f"Note titled {title!r} saved {note.modified_at[:10]}: {body[:400]}"
                items.append(
                    ExtractedItem(
                        content=content,
                        kind="semantic",
                        category="fact",
                        confidence=0.58,
                        observed_at=note.modified_at,
                        message_guids=[f"notes:{note.pk}"],
                        conversation_id="notes",
                        conversation_name="Notes",
                        speaker="Notes",
                    )
                )
            stats.extracted += len(items)
            stats.skipped += len(notes) - len(items)
            if self.apply and self._store is not None:
                stats.proposals += self._stage_items(items)
                with self._store.transaction() as conn:
                    write_watermark(conn, "notes", last_rowid=cursor_after, last_date=max_date)
            else:
                stats.proposals += len(items)
            cursor = cursor_after
            if remaining is not None:
                remaining -= len(notes)
            self._emit("notes", stats, current_rowid=cursor_after)
        return stats

    # -- reminders --------------------------------------------------------
    def _run_reminders(self) -> SourceStats:
        stats = SourceStats(source="reminders")
        paths = sorted(self.snapshot.glob(REMINDERS_GLOB))
        if not paths:
            stats.note = "missing snapshot file"
            return stats
        for path in paths:
            source = f"reminders:{path.name}"
            watermark = self._watermarks.get(source, {}).get("last_rowid", 0)
            remaining = self.limit
            cursor = watermark
            max_date = ""
            while remaining is None or remaining > 0:
                batch_limit = self.batch_size if remaining is None else min(self.batch_size, remaining)
                rows, cursor_after, batch_date = iter_reminders(path, after_pk=cursor, limit=batch_limit)
                if not rows:
                    break
                max_date = max(max_date, batch_date)
                stats.rows_seen += len(rows)
                stats.rows_new += len(rows)
                items: list[ExtractedItem] = []
                for reminder in rows:
                    if reminder.completed:
                        continue
                    due = f" due {reminder.due_at[:10]}" if reminder.due_at else ""
                    content = f"Open reminder: {reminder.title}{due}."
                    items.append(
                        ExtractedItem(
                            content=content,
                            kind="prospective",
                            category="commitment",
                            confidence=0.72,
                            observed_at=reminder.due_at or "",
                            message_guids=[f"{path.name}:reminder:{reminder.pk}"],
                            conversation_id="reminders",
                            conversation_name="Reminders",
                            speaker="Reminders",
                        )
                    )
                stats.extracted += len(items)
                stats.skipped += len(rows) - len(items)
                if self.apply and self._store is not None:
                    stats.proposals += self._stage_items(items)
                    with self._store.transaction() as conn:
                        write_watermark(conn, source, last_rowid=cursor_after, last_date=max_date)
                else:
                    stats.proposals += len(items)
                cursor = cursor_after
                if remaining is not None:
                    remaining -= len(rows)
                self._emit("reminders", stats, current_rowid=cursor_after)
        return stats

    # -- counted-only sources --------------------------------------------
    def _run_counted_only(self, name: str, path: Path, reader) -> SourceStats:
        stats = SourceStats(source=name)
        if not path.exists():
            stats.note = "missing snapshot file"
            return stats
        source = name
        watermark = self._watermarks.get(source, {}).get("last_rowid", 0)
        remaining = self.limit
        cursor = watermark
        while remaining is None or remaining > 0:
            batch_limit = self.batch_size if remaining is None else min(self.batch_size, remaining)
            rows, cursor_after = reader(path, after_pk=cursor, limit=batch_limit)
            if not rows:
                break
            stats.rows_seen += len(rows)
            stats.rows_new += len(rows)
            stats.skipped += len(rows)
            cursor = cursor_after
            if self.apply and self._store is not None:
                with self._store.transaction() as conn:
                    write_watermark(conn, source, last_rowid=cursor)
            if remaining is not None:
                remaining -= len(rows)
            self._emit(name, stats, current_rowid=cursor_after)
        stats.note = "counted only; no durable-fact policy for this source"
        return stats
