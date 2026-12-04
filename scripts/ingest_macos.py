#!/usr/bin/env python3
"""Ingest a macOS export snapshot into staged Cortex memory proposals.

    python3 scripts/ingest_macos.py --snapshot DIR --dry-run --limit 2000
    python3 scripts/ingest_macos.py --snapshot DIR --apply --db STAGING.db

Safe by default: without ``--apply`` nothing is written, not even a watermark.
``--apply`` writes only to the staging database via the existing
``memory_creation_proposals`` path; it refuses the live Cortex database.

The export directory is opened read-only.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))

import _bootstrap  # noqa: E402,F401  (loads the checkout as ``cortex``)

from cortex.macos_ingest.pipeline import DEFAULT_DB_NAME, IngestRunner  # noqa: E402


def _format_table(stats) -> str:
    headers = ("source", "rows seen", "new", "extracted", "proposals", "skipped", "note")
    rows = [stat.as_row() for stat in stats]
    totals = ("TOTAL",) + tuple(
        sum(int(row[index]) for row in rows)
        for index in range(1, 6)
    ) + ("",)
    widths = [
        max(len(str(row[index])) for row in rows + [headers, totals])
        for index in range(len(headers) - 1)
    ]
    widths.append(max(len(str(row[-1])) for row in rows + [headers]))

    def render(row) -> str:
        cells = [
            str(row[index]).ljust(widths[index]) if index < len(widths) - 1 else str(row[index])
            for index in range(len(headers))
        ]
        return "  ".join(cells).rstrip()

    lines = [render(headers), "  ".join("-" * width for width in widths)]
    lines.extend(render(row) for row in rows)
    lines.append("  ".join("-" * width for width in widths))
    lines.append(render(totals))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", required=True, help="directory holding messages.db and friends")
    parser.add_argument(
        "--db",
        default=None,
        help=f"staging Cortex database (default: <snapshot>/../{DEFAULT_DB_NAME})",
    )
    parser.add_argument("--dry-run", action="store_true", help="report counts and write nothing")
    parser.add_argument("--limit", type=int, default=None, help="max new rows per source")
    parser.add_argument("--apply", action="store_true", help="stage proposals and advance watermarks")
    parser.add_argument("--batch-size", type=int, default=2000)
    parser.add_argument("--llm", action="store_true", help="optional Jev second pass")
    args = parser.parse_args(argv)

    snapshot = Path(args.snapshot).expanduser()
    if not snapshot.is_dir():
        print(f"snapshot not found: {snapshot}", file=sys.stderr)
        return 2
    if args.limit is not None and args.limit < 0:
        print("--limit must be >= 0", file=sys.stderr)
        return 2

    apply = bool(args.apply) and not args.dry_run
    if args.apply and args.dry_run:
        print("--dry-run wins over --apply: nothing will be written", file=sys.stderr)

    runner = IngestRunner(
        snapshot,
        db_path=args.db,
        apply=apply,
        limit=args.limit,
        batch_size=args.batch_size,
        llm=args.llm,
    )
    print(f"snapshot : {snapshot}")
    print(f"database : {runner.db_path}")
    print(f"mode     : {'APPLY (staged proposals)' if apply else 'preview (no writes)'}")
    if args.limit is not None:
        print(f"limit    : {args.limit} new rows per source")
    print()

    with runner as ingest:
        stats = ingest.run()

    print(_format_table(stats))
    print()
    if apply:
        print("Proposals staged for review. Nothing was written to active memory.")
    else:
        print("Nothing was written. Re-run with --apply to stage proposals.")
    errors = [error for stat in stats for error in stat.errors]
    for error in errors:
        print(f"error: {error}", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
