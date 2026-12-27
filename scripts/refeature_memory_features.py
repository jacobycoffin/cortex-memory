#!/usr/bin/env python3
"""Bring stored feature vectors onto the text matching actually sees (#237)

    python3 scripts/refeature_memory_features.py --db DB                  # plan only
    python3 scripts/refeature_memory_features.py --db DB --run --batch 500
    python3 scripts/refeature_memory_features.py --db DB --verify

A plan run writes nothing. ``--run`` rewrites ``memory_features`` and
``feature_stats`` from ``match_text(content)`` - the same view the read-time
matcher uses since #236 - and writes a manifest. ``--verify`` exits 1 while the
index disagrees with the current indexer, so a half-finished backfill is visible.

``--db`` is required on purpose: this rewrites 1.2M rows, and the default for a
script like this should be "you said which store", not "~/.hermes happened".
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))

import _bootstrap  # noqa: E402,F401  (loads the checkout as ``cortex``)

from cortex import refeature  # noqa: E402
from cortex.store import CortexStore  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, help="Cortex database to work on.")
    parser.add_argument("--run", action="store_true", help="Apply the rewrite.")
    parser.add_argument("--verify", action="store_true", help="Report drift only; exit 1 if any.")
    parser.add_argument("--batch", type=int, default=500, help="Memories per commit (default 500).")
    parser.add_argument("--manifest", type=Path, help="Where to write the run manifest.")
    args = parser.parse_args()

    store = CortexStore(Path(args.db))
    try:
        if args.verify:
            checked = refeature.verify(store)
            print(
                f"{checked['memories_changed']} of {checked['memories']} memories disagree "
                f"with match_text() featurisation"
            )
            return 0 if checked["clean"] else 1
        summary = refeature.run(store, apply=args.run, batch=args.batch, manifest_path=args.manifest)
        verb = "rewrote" if args.run else "would rewrite"
        print(
            f"{verb} {summary['memories_changed']} of {summary['memories']} memories: "
            f"-{summary['features_removed']} +{summary['features_added']} features, "
            f"{summary['template_feature_rows_removed']} template rows "
            f"({summary['memories_losing_template_features']} memories)"
        )
        for feature, count in summary["top_removed"][:5]:
            print(f"  removed {feature:<24} {count}")
        if args.run:
            print(
                f"feature rows {summary['feature_rows_before']} -> {summary['feature_rows_after']}, "
                f"feature_stats {summary['feature_stats_after']}"
            )
        elif summary["memories_changed"]:
            print("plan only: nothing was written. Re-run with --run to apply.")
        return 0
    finally:
        store.close()


if __name__ == "__main__":
    raise SystemExit(main())
