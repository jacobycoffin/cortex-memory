#!/usr/bin/env python3
"""Post a scripted, content-free live trace for visualizer testing.

The sequence exercises the schema-1 event names the app consumes: recall
start, candidates, a graph hop, selection, recall end, write proposal/commit,
link creation, prune and a sleep cycle. Every memory id is fictional by default;
``--ids`` substitutes local fixture ids. Query-derived data is a truncated
hash only, so this script never sends or prints memory or query text.

    python3 scripts/cortex_live_demo.py
    python3 scripts/cortex_live_demo.py --ids ID_A,ID_B,ID_C --delay 0.15

The default target is ``http://127.0.0.1:8787/api/events``. Set
``CORTEX_LIVE_URL`` or pass ``--url`` to change it; ``CORTEX_LIVE_TOKEN`` or
``--token`` adds the bearer header. Delivery is the same fire-and-forget path
used by recall and write instrumentation.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import live_trace  # noqa: E402

DEFAULT_URL = "http://127.0.0.1:8787/api/events"
DEMO_IDS = (
    "00000000-0000-4000-8000-000000000001",
    "00000000-0000-4000-8000-000000000002",
    "00000000-0000-4000-8000-000000000003",
)
DEMO_SCORES = (0.91, 0.78, 0.64)


def _parse_ids(raw: str) -> list[str]:
    if not raw.strip():
        return list(DEMO_IDS)
    ids = [item.strip() for item in raw.split(",") if item.strip()]
    if not ids:
        raise SystemExit("--ids must contain at least one id")
    return ids


def _pick(ids: list[str], index: int) -> str:
    return ids[index % len(ids)]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--url",
        default=os.environ.get(live_trace.LIVE_URL_ENV, DEFAULT_URL),
        help="event endpoint (default: %(default)s)",
    )
    parser.add_argument(
        "--token",
        default=os.environ.get(live_trace.LIVE_TOKEN_ENV, ""),
        help="bearer token; prefer CORTEX_LIVE_TOKEN",
    )
    parser.add_argument("--ids", default="", help="comma-separated fixture memory ids")
    parser.add_argument("--delay", type=float, default=0.35, help="seconds between events")
    parser.add_argument("--trace-id", default="", help="reuse an existing trace id")
    parser.add_argument("--session-id", default="cortex-live-demo")
    args = parser.parse_args(argv)

    ids = _parse_ids(args.ids)
    scores = [DEMO_SCORES[index % len(DEMO_SCORES)] for index in range(len(ids))]
    os.environ[live_trace.LIVE_URL_ENV] = args.url
    if args.token.strip():
        os.environ[live_trace.LIVE_TOKEN_ENV] = args.token.strip()
    else:
        os.environ.pop(live_trace.LIVE_TOKEN_ENV, None)

    trace_id = args.trace_id.strip() or live_trace.new_trace_id()
    query_digest = live_trace.hash_query(trace_id)
    delay = max(0.0, float(args.delay))
    queued = 0

    def send(event: str, **fields: object) -> None:
        nonlocal queued
        payload = live_trace.emit(event, **fields)
        if payload is None:
            raise SystemExit(f"live trace URL is not configured or is not http(s): {args.url}")
        queued += 1
        if delay:
            time.sleep(delay)
        # A scripted demo must arrive in order; production emit stays fire-and-forget.
        live_trace.flush(1.0)

    with live_trace.trace_context(trace_id=trace_id, session_id=args.session_id):
        send("recall.start", query_hash=query_digest)
        send("recall.candidates", memory_ids=ids, score=scores)
        send(
            "recall.hop",
            memory_ids=[_pick(ids, 1)],
            edge={
                "src": _pick(ids, 0),
                "dst": _pick(ids, 1),
                "src_id": _pick(ids, 0),
                "dst_id": _pick(ids, 1),
                "relation": "related",
            },
        )
        send("recall.select", memory_ids=[_pick(ids, 0)], score=[scores[0]])
        send(
            "recall.end",
            memory_ids=[_pick(ids, 0)],
            score=[scores[0]],
            latency_ms=42.0,
            query_hash=query_digest,
        )
        send("write.propose", memory_ids=[_pick(ids, 2)])
        send("write.commit", memory_ids=[_pick(ids, 2)], created=True)
        send(
            "link.create",
            memory_ids=[_pick(ids, 0), _pick(ids, 2)],
            edge={
                "src": _pick(ids, 0),
                "dst": _pick(ids, 2),
                "src_id": _pick(ids, 0),
                "dst_id": _pick(ids, 2),
                "relation": "related",
            },
            score=0.5,
        )
        send(
            "prune.apply",
            memory_ids=[_pick(ids, 2)],
            from_state="active",
            to_state="archived",
        )
        send("sleep.start", latency_ms=0.0)
        send("sleep.end", latency_ms=1.0)

    live_trace.flush(1.0)
    print(f"queued {queued} live events for trace {trace_id} at {args.url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
