# The Cortex brain surface

The brain is the app's primary surface. It is a separate native window backed by
`app/brain.html`, and it is a live view of the same SQLite snapshot the
constellation reads.

## What is on screen

- A real Grab3D **Human Brain** mesh (CC0 1.0), quadric-decimated to about 60k
  triangles and stored locally in `app/brain-surface.js`.
- A translucent WebGL surface with per-vertex normals and a headlight, so the
  gyri and sulci read at every angle. The 2D canvas draws memories, edges,
  labels, selection, and event motion on top.
- The memory field is deterministic: slots come from the mesh interior and are
  assigned to functional regions once. Nothing moves when the user is idle.
- The shell fades as the camera zooms in, keeping the selected memory readable
  during a fly-in.

## Controls

| Input | Action |
| --- | --- |
| drag | orbit (360° yaw, pitch clamped near ±83°) |
| shift-drag | pan |
| wheel / pinch | zoom to cursor |
| double-click | fit and reset the camera |
| arrow keys | orbit in small steps |
| search | FTS5 over the full memory table, arrow keys to move, Enter to fly |
| `fit` | reset camera |
| `esc` | clear search and selection |

Inertia runs only after a release and decays to zero. Reduced-motion mode skips
inertia and the fly-in animation.

## Live event contract

Schema version 1 envelopes always carry:

```
schema_version, trace_id, span_id, seq, ts, event,
memory_ids, edge, score, latency_ms, query_hash, session_id
```

State transitions may add `from_state`, `to_state`, `created`, `archived`.
Payloads never carry memory text, query text, reasons, or message bodies.

| Event | Motion |
| --- | --- |
| `recall.start` | scan wave |
| `recall.candidates` / `recall.candidate` | candidate flashes |
| `recall.hop` | comet along an edge |
| `recall.select` / `recall.inject` | held bright glyph |
| `recall.end` | closing wave |
| `write.propose` / `write.commit` | new node birth |
| `link.create` | synapse spark |
| `prune.apply` / `archive` | target fades and is marked archived |
| `sleep.start` / `sleep.end` | slow wave |

The app coalesces and caps animation work. A recall with hundreds of candidates
flashes at most 80 nodes and reports the event count in the rail.

## Delivery

- `POST /api/events` accepts one envelope. If `CORTEX_LIVE_TOKEN` is set, the
  request must carry `Authorization: Bearer <token>`.
- `GET /api/events/stream` is SSE with keepalives.
- `GET /api/events/replay?since=<seq>` returns the ring buffer (2,000 events).
- `GET /api/live` returns the current event count.

The engine side lives in `live_trace.py`:

- `emit()` builds the envelope and hands it to a daemon thread. Recall never
  waits on the visualizer.
- `CORTEX_LIVE_URL` overrides the target.
- If the environment is unset, the emitter reads `~/.cortex/live.json`, which
  the app server writes with mode `0600`, its loopback URL, token, and pid. A
  stale or dead pid is ignored, and only loopback hosts are accepted.
- `CORTEX_LIVE_DISCOVERY` overrides the discovery path for tests.

Instrumented choke points: `mcp_server._call_tool`, `CortexMemory.recall`,
`CortexStore.add_edge`, and `CortexStore.set_state`. MCP responses include a
`trace_id` so an agent can correlate a tool call with the motion it caused.

## Snapshot watcher

The server also watches the snapshot database. New `memories` rows become
`write.commit`, new `edges` become `link.create`, and new
`lifecycle_events` become `prune.apply` or `archive`. This keeps the brain live
for processes that write directly to SQLite without using the engine.

## Privacy and security

- Event payloads contain identifiers, scores, timings, and a truncated query
  hash only.
- The server stays on `127.0.0.1`; the discovery file is private and rejects
  non-loopback URLs.
- The app is read-only for memories. Prune still applies to the local sandbox,
  never to the live snapshot.

## Performance

- No rAF loop when idle; animation frames stop when the event queue is empty.
- WebGL draws the shell in two passes (back faces, then front faces).
- The headless Chrome benchmark is about 3.7 ms average and 9.8 ms p95 per
  draw with 3,869 nodes, 7,636 edges, and 60k shell triangles.
- The shell asset is ~0.9 MB and loads locally in about 25 ms.
