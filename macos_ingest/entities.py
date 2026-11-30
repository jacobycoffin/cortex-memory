"""Resolve handles and chats to stable person / group entity ids.

A phone number that never appears in Contacts must stay a handle — inventing a
name is worse than an ugly but stable id.  Entity ids are deterministic, so the
same person resolves to the same id on every import run and later queries can
find every fact about "Mom" even when the export has no Contacts entry for her.
"""

from __future__ import annotations

import re
import sqlite3
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

_SLUG_STRIP = re.compile(r"[^a-z0-9]+")
_PHONE_DIGITS = re.compile(r"\d")
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# Contact tables in an AddressBook export are versioned; every lookup below is
# optional so a partial export never sinks the run.
_CONTACT_TABLES = ("ZABCDRECORD",)


def _slug(value: str, *, limit: int = 60) -> str:
    folded = unicodedata.normalize("NFKD", value or "").encode("ascii", "ignore").decode()
    slug = _SLUG_STRIP.sub("-", folded.casefold()).strip("-")
    return slug[:limit] or "unknown"


def normalize_handle(handle: str) -> str:
    """Canonical lookup key for a phone number / email / raw handle."""

    value = (handle or "").strip()
    if not value:
        return ""
    if _EMAIL.match(value.casefold()):
        return value.casefold()
    digits = "".join(_PHONE_DIGITS.findall(value))
    if len(digits) >= 7:
        return digits
    return value.casefold()


def person_entity_id(name: str) -> str:
    return f"person:{_slug(name)}"


def group_entity_id(name: str) -> str:
    return f"group:{_slug(name)}"


def handle_entity_id(handle: str) -> str:
    return f"handle:{_slug(normalize_handle(handle) or handle)}"


@dataclass(frozen=True)
class Entity:
    entity_id: str
    display_name: str
    kind: str  # person | group | handle


class EntityResolver:
    """Contacts-backed handle resolution with deterministic fallbacks."""

    def __init__(
        self,
        contacts: dict[str, Entity] | None = None,
        *,
        me: Entity | None = None,
    ) -> None:
        self._contacts = dict(contacts or {})
        self.me = me or Entity(person_entity_id("User"), "User", "person")

    # -- construction -----------------------------------------------------
    @classmethod
    def from_snapshot(cls, snapshot_dir: str | Path) -> "EntityResolver":
        path = Path(snapshot_dir) / "contacts.db"
        if not path.exists():
            return cls()
        try:
            conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA query_only=ON")
        except sqlite3.Error:
            return cls()
        try:
            return cls.from_connection(conn)
        finally:
            conn.close()

    @classmethod
    def from_connection(cls, conn: sqlite3.Connection) -> "EntityResolver":
        contacts: dict[str, Entity] = {}
        me: Entity | None = None
        try:
            rows = conn.execute(
                "SELECT Z_PK, ZFIRSTNAME, ZLASTNAME, ZNICKNAME, ZORGANIZATION, ZME "
                "FROM ZABCDRECORD"
            ).fetchall()
        except sqlite3.Error:
            return cls()
        for row in rows:
            first = (row["ZFIRSTNAME"] or "").strip()
            last = (row["ZLASTNAME"] or "").strip()
            nickname = (row["ZNICKNAME"] or "").strip()
            organization = (row["ZORGANIZATION"] or "").strip()
            name = " ".join(part for part in (first, last) if part) or nickname or organization
            if not name:
                continue
            entity = Entity(person_entity_id(name), name, "person")
            if row["ZME"]:
                me = entity
            self_pk = row["Z_PK"]
            for table, column in (
                ("ZABCDPHONENUMBER", "ZFULLNUMBER"),
                ("ZABCDEMAILADDRESS", "ZADDRESS"),
                ("ZABCDMESSAGINGADDRESS", "ZADDRESS"),
            ):
                try:
                    values = conn.execute(
                        f"SELECT {column} AS value FROM {table} WHERE ZOWNER=?",
                        (self_pk,),
                    ).fetchall()
                except sqlite3.Error:
                    continue
                for value_row in values:
                    key = normalize_handle(str(value_row["value"] or ""))
                    if key:
                        contacts.setdefault(key, entity)
        return cls(contacts, me=me)

    # -- lookup -----------------------------------------------------------
    def lookup_handle(self, handle: str) -> Entity | None:
        key = normalize_handle(handle)
        if not key:
            return None
        entity = self._contacts.get(key)
        if entity:
            return entity
        # Country-code prefixes differ between exports; compare the last ten
        # digits only when both sides have at least that many.
        if len(key) >= 10:
            suffix = key[-10:]
            for known, candidate in self._contacts.items():
                if len(known) >= 10 and known[-10:] == suffix:
                    return candidate
        return None

    def resolve_handle(self, handle: str) -> Entity:
        entity = self.lookup_handle(handle)
        if entity:
            return entity
        return Entity(handle_entity_id(handle), handle or "unknown", "handle")

    def resolve_conversation(
        self,
        chat_name: str | None,
        chat_guid: str | None,
        handles: Iterable[str],
    ) -> Entity:
        handle_list = [handle for handle in handles if handle]
        name = (chat_name or "").strip()
        if name:
            # A display name on a one-to-one chat is the person's chosen name
            # ("Mom"); on a group it names the group.
            if len(handle_list) > 1:
                return Entity(group_entity_id(name), name, "group")
            return Entity(person_entity_id(name), name, "person")
        if len(handle_list) == 1:
            return self.resolve_handle(handle_list[0])
        if len(handle_list) > 1:
            label = chat_guid or "group-chat"
            return Entity(group_entity_id(label), f"Group {label}", "group")
        label = chat_guid or "unknown-chat"
        return Entity(group_entity_id(label), f"Group {label}", "group")

    def speaker(self, *, from_me: bool, handle: str) -> Entity:
        if from_me:
            return self.me
        return self.resolve_handle(handle)
