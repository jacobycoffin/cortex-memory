"""macOS export → staged Cortex memory proposals.

Turns an iMessage / Notes / Reminders export into *proposals* — never active
memories.  The package is read-only on the export and writes only to a staging
Cortex database (``ingest_watermarks`` plus the existing
``memory_creation_proposals`` table).

Design rules:

* **Incremental** — every source advances a ROWID watermark, so re-running the
  same snapshot imports nothing new.
* **Extraction, not dumping** — heuristics select durable facts, commitments,
  preferences and specifics from conversations; chatter is skipped.
* **Evidence** — every proposal carries the source message GUIDs, the resolved
  conversation entity, the observation date and a confidence.
* **No second writer** — proposals go through ``CortexStore.propose_memory_creation``
  with ``storage_policy="review_required"``.
"""

from .attributed_body import decode_attributed_body
from .entities import Entity, EntityResolver
from .extract import ExtractedItem, extract_messages
from .pipeline import IngestRunner, SourceStats
from .watermark import WATERMARK_DDL, read_watermarks

__all__ = [
    "WATERMARK_DDL",
    "Entity",
    "EntityResolver",
    "ExtractedItem",
    "IngestRunner",
    "SourceStats",
    "decode_attributed_body",
    "extract_messages",
    "read_watermarks",
]
